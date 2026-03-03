"""
telemetria.py – Motor de telemetria + Closed-Loop Auto-Tune
Modelo: Zongshen 200cc Injetado PROMOT 5 (ZS200GY / Batlo 200)

═══════════════════════════════════════════════════════════════
  ARQUITETURA DO CLOSED-LOOP (malha fechada)
═══════════════════════════════════════════════════════════════

  Sensores Físicos
       │
       ▼
  WidebandSensor  ──  Modelo da sonda Bosch LSU 4.9
  (AFR real medido com ruído, atraso de resposta 300 ms)
       │
       ▼
  TargetAFRMap  ──  Tabela 5×5 AFR alvo (RPM × Carga)
  (define o AFR ideal para cada ponto de operação)
       │
       ▼
  ClosedLoopController  ──  Controlador PI
  (calcula erro → fuel_trim % → abre bico injetor por mais/menos tempo)
       │
       ▼
  Injetor  ──  Pulso atualizado em tempo real (ms)
  (realimenta o modelo de AFR → fecha a malha)

═══════════════════════════════════════════════════════════════

Especificações físicas do ZS200 PROMOT 5:
  Cilindrada:       199 cc, 1 cil., 4T, SOHC
  Potência:         16 HP (11.9 kW) @ 8 000 RPM
  Torque máximo:    14.5 Nm @ 6 500 RPM
  Caixa:            5 marchas manuais
  RPM idle:         1 400 ± 100 RPM
  Corte eletrônico: 9 200 RPM
  Velocidade máx.:  115 km/h
  Compressão:       9.3 : 1
  Injeção:          EFI monocorpo
  Sonda wideband:   Bosch LSU 4.9 (usada no auto-tune)
"""

import math
import random
from typing import Callable, List, Optional
from kivy.clock import Clock

# Hardware layer — import protegido para não quebrar em ambientes sem pyserial/bleak
try:
    from hw.hardware import HardwareLayer, ConnectionMode, SensorReading
    _HW_AVAILABLE = True
except ImportError:
    _HW_AVAILABLE = False
    HardwareLayer = None  # type: ignore


# ═══════════════════════════════════════════════════════════════════════════
# Curva de torque do ZS200 (interpolação linear por pontos de dyno)
# ═══════════════════════════════════════════════════════════════════════════

_TORQUE_CURVE: List[tuple] = [
    (0,    0.0),
    (1400, 8.5),
    (2000, 10.2),
    (3000, 12.0),
    (4000, 13.1),
    (5000, 13.8),
    (6000, 14.3),
    (6500, 14.5),   # pico de torque
    (7000, 14.2),
    (7500, 13.8),
    (8000, 12.9),   # pico de potência
    (8500, 11.8),
    (9000, 10.0),
    (9200,  0.0),   # corte eletrônico
]

# Relações de transmissão ZS200 PROMOT 5 – 5 marchas
_GEAR_RATIOS: List[float] = [0.0, 3.05, 1.85, 1.32, 1.05, 0.88]

# Fator RPM → km/h por marcha (pneu 90/90-18, circunf. ≈ 1.703 m)
_TIRE_CIRC_M: float = math.pi * 0.542
_RPM_TO_KMH: List[float] = [0.0] + [
    (_TIRE_CIRC_M * 60.0) / (r * 1000.0) for r in _GEAR_RATIOS[1:]
]


def _interp_torque(rpm: float) -> float:
    """Torque interpolado (Nm) da curva de dyno do ZS200."""
    if rpm <= _TORQUE_CURVE[0][0]:
        return 0.0
    if rpm >= _TORQUE_CURVE[-1][0]:
        return 0.0
    for i in range(len(_TORQUE_CURVE) - 1):
        r0, t0 = _TORQUE_CURVE[i][0], _TORQUE_CURVE[i][1]
        r1, t1 = _TORQUE_CURVE[i + 1][0], _TORQUE_CURVE[i + 1][1]
        if r0 <= rpm <= r1:
            frac = (rpm - r0) / (r1 - r0)
            return t0 + frac * (t1 - t0)
    return 0.0


# ═══════════════════════════════════════════════════════════════════════════
# COMPONENTE 1 — Sonda Wideband  (modelo Bosch LSU 4.9)
# ═══════════════════════════════════════════════════════════════════════════

class WidebandSensor:
    """
    Simula uma sonda wideband Bosch LSU 4.9.

    Características modeladas:
      - Faixa de medição: 10.0 – 20.0 λ em AFR (gasolina: ÷ 14.7)
      - Precisão: ±0.05 AFR em operação normal
      - Tempo de resposta (t50): ~300 ms → modelado como filtro de 1ª ordem
      - Aquecimento: necessita ~20 s antes de ficar ativa (leitura = 0 antes)
    """
    RESPONSE_TIME_S: float = 0.30    # tempo de resposta t50 (s)
    WARMUP_TIME_S:   float = 20.0    # tempo de aquecimento (s)
    NOISE_STD:       float = 0.05    # desvio padrão do ruído (AFR)
    AFR_MIN:         float = 10.0
    AFR_MAX:         float = 20.0

    def __init__(self) -> None:
        self._reading:   float = 0.0    # leitura filtrada atual
        self._elapsed:   float = 0.0    # tempo de funcionamento (s)
        self.is_ready:   bool  = False  # sensor aquecido?

    def update(self, true_afr: float, dt: float) -> float:
        """
        Atualiza a leitura da sonda dado o AFR real do motor.
        Retorna o AFR medido (com atraso e ruído).
        """
        self._elapsed += dt

        if self._elapsed < self.WARMUP_TIME_S:
            self.is_ready = False
            return 0.0

        self.is_ready = True

        # Filtro de 1ª ordem: τ = RESPONSE_TIME_S
        alpha = 1.0 - math.exp(-dt / self.RESPONSE_TIME_S)
        self._reading += alpha * (true_afr - self._reading)

        # Ruído de sensor (gaussiano, ±0.05 AFR)
        noisy = self._reading + random.gauss(0, self.NOISE_STD)
        return max(self.AFR_MIN, min(self.AFR_MAX, noisy))


# ═══════════════════════════════════════════════════════════════════════════
# COMPONENTE 2 — Tabela de AFR Alvo (Target Map 5×5)
# ═══════════════════════════════════════════════════════════════════════════

class TargetAFRMap:
    """
    Mapa bidimensional de AFR alvo (RPM × Carga/Throttle).

    Eixo X: 5 zonas de RPM  → [idle, baixo, médio, alto, WOT]
    Eixo Y: 5 zonas de carga → [decel, leve, cruise, forte, plena]

    Os valores refletem o mapa EFI padrão do ZS200 PROMOT 5.
    Podem ser sobrescritos pelo usuário (simulando um re-map de ECU).
    """

    # RPM breakpoints
    _RPM_ZONES: List[float] = [1_400, 3_000, 5_000, 7_000, 9_200]

    # Throttle breakpoints (0.0–1.0)
    _LOAD_ZONES: List[float] = [0.10, 0.25, 0.50, 0.75, 1.00]

    # Tabela AFR alvo [load_zone][rpm_zone]
    # Linhas = carga crescente;  Colunas = RPM crescente
    _TABLE: List[List[float]] = [
        # idle   baixo  médio  alto   WOT
        [15.5,   15.3,  15.2,  15.0,  14.8],   # decel  (muito pobre – corte parcial)
        [14.9,   14.8,  14.7,  14.6,  14.4],   # leve
        [14.7,   14.7,  14.7,  14.5,  14.2],   # cruzeiro (estequiométrico)
        [14.5,   14.3,  14.0,  13.7,  13.4],   # forte
        [14.2,   13.8,  13.5,  13.2,  13.1],   # plena / WOT (rica – potência máx.)
    ]

    def lookup(self, rpm: float, throttle: float) -> float:
        """Interpola bilinearmente o AFR alvo para (RPM, throttle)."""
        # índice RPM
        xi = self._zone_index(rpm, self._RPM_ZONES)
        # índice carga
        yi = self._zone_index(throttle, self._LOAD_ZONES)
        return self._TABLE[yi][xi]

    @staticmethod
    def _zone_index(value: float, breakpoints: List[float]) -> int:
        for i in range(len(breakpoints) - 1):
            if value <= breakpoints[i + 1]:
                return i
        return len(breakpoints) - 2


# ═══════════════════════════════════════════════════════════════════════════
# COMPONENTE 3 — Controlador PI de Malha Fechada (Auto-Tune)
# ═══════════════════════════════════════════════════════════════════════════

class ClosedLoopController:
    """
    Controlador PI que ajusta o tempo de abertura do injetor (fuel_trim)
    para manter o AFR medido próximo ao AFR alvo.

    Equação de controle PI:
        erro        = AFR_real − AFR_alvo
        fuel_trim   = Kp × erro + Ki × ∫erro dt    (acumulado)

    Interpretação física:
        erro > 0  →  mistura POBRE  →  fuel_trim > 0  →  abre injetor mais tempo
        erro < 0  →  mistura RICA   →  fuel_trim < 0  →  abre injetor menos tempo

    Limites de segurança: ±25% (evita mapas fora do alcance do injetor)
    """

    # Ganhos calibrados para injetor de 110 cc/min (ZS200)
    Kp: float =  4.5   # ganho proporcional  (resposta rápida)
    Ki: float =  0.8   # ganho integral       (corrige erro residual)

    # Limite de trim (±25% do pulso base)
    TRIM_MAX: float =  25.0
    TRIM_MIN: float = -25.0

    # Zona morta: erros < 0.08 AFR não ativam correção (evita caça)
    DEADBAND: float = 0.08

    # Pulso base do injetor (ms) @ idle, sem correção
    BASE_PW_IDLE_MS: float = 2.8
    BASE_PW_WOT_MS:  float = 8.5

    def __init__(self) -> None:
        self._integral:       float = 0.0
        self.fuel_trim_pct:   float = 0.0   # % de correção atual
        self.afr_error:       float = 0.0   # AFR_real − AFR_alvo
        self.injector_pw_ms:  float = self.BASE_PW_IDLE_MS
        self.status:          str   = "AGUARDANDO SENSOR"
        self.correction_log:  List[float] = [0.0] * 30  # histórico de trim

    def update(self, afr_real: float, afr_target: float,
               throttle: float, dt: float, sensor_ready: bool) -> None:
        """
        Executa um passo do controlador PI.

        Args:
            afr_real:     AFR medido pela sonda wideband
            afr_target:   AFR alvo do mapa
            throttle:     posição do acelerador (0–1)
            dt:           intervalo de tempo (s)
            sensor_ready: True quando a sonda já aqueceu
        """
        if not sensor_ready or afr_real <= 0:
            self.status = "SENSOR AQUECENDO..."
            return

        self.afr_error = afr_real - afr_target

        # Zona morta: não corrige variações menores que 0.08 AFR
        if abs(self.afr_error) < self.DEADBAND:
            self.status = "MISTURA IDEAL ✓"
            # Decai suavemente o integral para zero quando dentro da faixa
            self._integral *= 0.98
        else:
            # Acumula erro integral (anti-windup)
            self._integral += self.afr_error * dt
            self._integral = max(self.TRIM_MIN / self.Ki,
                                 min(self.TRIM_MAX / self.Ki, self._integral))

            if self.afr_error > 0:
                self.status = f"POBRE  →  +{abs(self.afr_error):.2f} AFR acima do alvo"
            else:
                self.status = f"RICA   →  {self.afr_error:.2f} AFR abaixo do alvo"

        # Saída do PI: fuel_trim em %
        raw_trim = self.Kp * self.afr_error + self.Ki * self._integral
        self.fuel_trim_pct = max(self.TRIM_MIN, min(self.TRIM_MAX, raw_trim))

        # Pulso do injetor (ms): interpolado entre idle e WOT, ajustado pelo trim
        base_pw = self.BASE_PW_IDLE_MS + (self.BASE_PW_WOT_MS - self.BASE_PW_IDLE_MS) * throttle
        self.injector_pw_ms = base_pw * (1.0 + self.fuel_trim_pct / 100.0)
        self.injector_pw_ms = max(0.5, min(12.0, self.injector_pw_ms))

        # Histórico de trim para gráfico
        self.correction_log.pop(0)
        self.correction_log.append(round(self.fuel_trim_pct, 2))

    @property
    def correction_direction(self) -> str:
        """Retorna seta visual da direção da correção."""
        if self.fuel_trim_pct > 0.5:
            return "▲ MAIS COMBUSTÍVEL"
        if self.fuel_trim_pct < -0.5:
            return "▼ MENOS COMBUSTÍVEL"
        return "◆ ESTÁVEL"


# ═══════════════════════════════════════════════════════════════════════════
# CONTROLADOR PRINCIPAL
# ═══════════════════════════════════════════════════════════════════════════

class TelemetryController:
    """
    Orquestra toda a simulação do ZS200 PROMOT 5 + Closed-Loop Auto-Tune.
    """

    TICK_RATE:   float = 1 / 20    # 20 Hz
    HISTORY_LEN: int   = 30

    # Limites físicos
    RPM_IDLE:    float = 1_400.0
    RPM_MAX:     float = 9_200.0
    RPM_POWER:   float = 8_000.0
    SPEED_MAX:   float = 115.0
    GEARS:       int   = 5

    AFR_NOMINAL: float = 14.7
    AFR_IDLE:    float = 14.9
    AFR_WOT:     float = 13.1
    AFR_DECEL:   float = 15.5

    TEMP_IDLE:   float = 88.0
    TEMP_CRUISE: float = 95.0
    TEMP_MAX:    float = 115.0
    TEMP_COLD:   float = 30.0

    VOLT_IDLE:   float = 13.0
    VOLT_CRUISE: float = 14.1
    VOLT_BATT:   float = 12.6

    def __init__(self, hw: Optional[object] = None) -> None:
        self._listeners:   List[Callable] = []
        self._clock_event: Optional[object] = None
        self._hw = hw   # HardwareLayer externo (None → simulação)

        # ── Subsistemas ──────────────────────────────────────────
        self.wideband:   WidebandSensor       = WidebandSensor()
        self.target_map: TargetAFRMap         = TargetAFRMap()
        self.closed_loop: ClosedLoopController = ClosedLoopController()

        # ── Estado do motor ──────────────────────────────────────────
        self.rpm:        float = self.RPM_IDLE
        self.gear:       int   = 1
        self.speed:      float = 0.0
        self.rpm_angle:  float = 0.0
        self.throttle:   float = 0.3
        self.torque:     float = 0.0
        self.power_hp:   float = 0.0
        self._afr_true:  float = self.AFR_IDLE
        self.afr_measured: float = 0.0

        # ── Históricos ────────────────────────────────────────────────
        self.afr:      List[float] = [self.AFR_IDLE]  * self.HISTORY_LEN
        self.temp:     List[float] = [self.TEMP_COLD] * self.HISTORY_LEN
        self.voltage:  List[float] = [self.VOLT_BATT] * self.HISTORY_LEN
        self.rpm_hist: List[float] = [self.RPM_IDLE]  * self.HISTORY_LEN

        # ── Status ─────────────────────────────────────────────────────
        self.motor_ok:  bool = True
        self.lambda_ok: bool = True
        self.hw_mode:   str  = "SIMULAÇÃO"   # exibido na barra de status

        self._sim_time: float = 0.0

    # ─────────────────────────────────────────────────────────────────────
    # Snapshot público
    # ─────────────────────────────────────────────────────────────────────

    @property
    def data(self) -> dict:
        cl = self.closed_loop
        wb = self.wideband
        afr_target = self.target_map.lookup(self.rpm, self.throttle)

        return {
            # Motor
            "speed":          int(self.speed),
            "rpm":            int(self.rpm),
            "rpm_angle":      self.rpm_angle,
            "gear":           self.gear,
            "throttle":       round(self.throttle * 100.0, 1),
            "torque":         round(self.torque, 1),
            "power_hp":       round(self.power_hp, 1),

            # Lambda / AFR
            "afr":            list(self.afr),               # histórico (medido)
            "afr_real":       round(self.afr_measured, 2),  # última leitura
            "afr_target":     round(afr_target, 2),         # alvo do mapa
            "afr_error":      round(cl.afr_error, 2),
            "sensor_ready":   wb.is_ready,

            # Closed-Loop
            "fuel_trim_pct":      round(cl.fuel_trim_pct, 1),
            "injector_pw_ms":     round(cl.injector_pw_ms, 2),
            "cl_status":          cl.status,
            "cl_direction":       cl.correction_direction,
            "correction_log":     list(cl.correction_log),  # histórico trim

            # Temperatura / Elétrico
            "temp":           list(self.temp),
            "voltage":        list(self.voltage),
            "rpm_hist":       list(self.rpm_hist),

            # Saúde
            "motor_ok":       self.motor_ok,
            "lambda_ok":      self.lambda_ok,

            # Hardware
            "hw_mode":        self.hw_mode,
        }

    # ─────────────────────────────────────────────────────────────────────
    # API pública
    # ─────────────────────────────────────────────────────────────────────

    def add_listener(self, callback: Callable) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)

    def start(self) -> None:
        if self._clock_event is None:
            self._clock_event = Clock.schedule_interval(self._tick, self.TICK_RATE)

    def stop(self) -> None:
        if self._clock_event is not None:
            Clock.unschedule(self._clock_event)
            self._clock_event = None

    # ─────────────────────────────────────────────────────────────────────
    # Loop principal
    # ─────────────────────────────────────────────────────────────────────

    def _tick(self, dt: float) -> None:
        self._sim_time += dt

        # ── Se hardware real conectado, usa leitura do sensor ──────────
        if self._hw is not None and _HW_AVAILABLE:
            hw = self._hw  # type: ignore
            if not hw.is_simulation and hw.state.name == "CONNECTED":
                r = hw.latest_reading
                self.rpm      = float(r.rpm)
                self.throttle = r.tps / 100.0
                self.speed    = r.speed_kmh
                self.gear     = r.gear
                self._afr_true = r.afr
                # temperatura e voltèagem: passa direto para os históricos
                self.temp.pop(0); self.temp.append(r.temp)
                self.voltage.pop(0); self.voltage.append(r.voltage)
                self.rpm_angle = (self.rpm / self.RPM_MAX) * 280.0
                self.hw_mode = f"SERIAL ({hw._port})" if hasattr(hw, '_port') else "SERIAL"
                # pula simulação física, vai direto para closed-loop e derivados
                self._run_closed_loop(dt)
                # envia correção de volta ao ESP32
                hw.send_fuel_trim(self.closed_loop.fuel_trim_pct)
                self._update_derived()
                self._notify_listeners()
                return

        # ── Modo simulação (sem hardware) ───────────────────────────
        self.hw_mode = "SIMULAÇÃO"
        self._simulate_throttle()
        self._simulate_rpm_and_speed()
        self._simulate_afr_open_loop()
        self._run_closed_loop(dt)
        self._simulate_temperature(dt)
        self._simulate_voltage()
        self._update_derived()
        self._notify_listeners()

    # ─────────────────────────────────────────────────────────────────────
    # Modelos físicos
    # ─────────────────────────────────────────────────────────────────────

    def _simulate_throttle(self) -> None:
        """Padrão de condução realista: seno de ~30 s + ruído."""
        base  = 0.5 + 0.4 * math.sin(self._sim_time * 0.21)
        noise = random.gauss(0, 0.04)
        self.throttle = max(0.05, min(1.0, base + noise))

    def _simulate_rpm_and_speed(self) -> None:
        """RPM com inércia de 0.8 s; câmbio automático; velocidade com inércia 3 s."""
        rpm_target = self.RPM_IDLE + (self.RPM_MAX - self.RPM_IDLE) * self.throttle
        rpm_target = max(self.RPM_IDLE, min(self.RPM_MAX, rpm_target))

        alpha = 1.0 - math.exp(-self.TICK_RATE / 0.8)
        self.rpm += alpha * (rpm_target - self.rpm)
        self.rpm  = max(self.RPM_IDLE * 0.9, min(self.RPM_MAX, self.rpm))

        if self.rpm > 7_800:
            self.gear = min(self.GEARS, self.gear + 1)
        elif self.rpm < 2_200 and self.gear > 1:
            self.gear = max(1, self.gear - 1)

        kmh_per_rpm  = _RPM_TO_KMH[self.gear]
        speed_target = max(0.0, min(self.SPEED_MAX, self.rpm * kmh_per_rpm))
        alpha_v      = 1.0 - math.exp(-self.TICK_RATE / 3.0)
        self.speed  += alpha_v * (speed_target - self.speed)
        self.speed   = max(0.0, min(self.SPEED_MAX, self.speed))

        self.rpm_angle = (self.rpm / self.RPM_MAX) * 280.0

    def _simulate_afr_open_loop(self) -> None:
        """
        Calcula o AFR 'verdadeiro' interno com base no mapa EFI original +
        perturbação de escapamento (simula moto pobre após troca de pipe).

        O closed-loop vai corrigir esta perturbação para atingir o alvo.
        """
        t = self.throttle
        if t < 0.12:
            base_afr = self.AFR_DECEL
        elif t < 0.35:
            base_afr = self.AFR_IDLE
        elif t < 0.75:
            base_afr = self.AFR_NOMINAL
        else:
            wot_frac = (t - 0.75) / 0.25
            base_afr = self.AFR_NOMINAL + (self.AFR_WOT - self.AFR_NOMINAL) * wot_frac

        # ── PERTURBAÇÃO: escapamento esportivo deixa mistura mais POBRE ──
        # Simula o aumento de fluxo de ar sem reajuste de injeção.
        # O closed-loop detecta isso e injeta mais combustível para compensar.
        exhaust_lean_bias = 0.6 * math.sin(self._sim_time * 0.08 + 1.2) + 0.3
        # (varia entre −0.3 e +0.9 AFR extra = pobre)

        # Aplica correção do fuel_trim do controlador PI
        trim_factor = 1.0 + self.closed_loop.fuel_trim_pct / 100.0
        # AFR é inversamente proporcional ao combustível:
        # mais combustível → menor AFR (mais rico)
        corrected_afr = (base_afr + exhaust_lean_bias) / trim_factor

        self._afr_true = max(10.0, min(19.0, corrected_afr))

        # Adiciona ao histórico do gráfico (AFR medido já filtrado pela sonda)
        self.afr.pop(0)
        self.afr.append(round(self.afr_measured if self.wideband.is_ready
                              else self._afr_true, 2))

    def _run_closed_loop(self, dt: float) -> None:
        """
        Lê a sonda wideband → consulta mapa alvo → atualiza controlador PI.
        """
        # Sonda lê o AFR real com atraso e ruído
        self.afr_measured = self.wideband.update(self._afr_true, dt)

        # Alvo do mapa para o ponto de operação atual
        afr_target = self.target_map.lookup(self.rpm, self.throttle)

        # Executa o PI
        self.closed_loop.update(
            afr_real   = self.afr_measured,
            afr_target = afr_target,
            throttle   = self.throttle,
            dt         = dt,
            sensor_ready = self.wideband.is_ready,
        )

    def _simulate_temperature(self, dt: float) -> None:
        """Modelo térmico: constante de tempo 180 s, refrigerado a ar."""
        rpm_load    = self.rpm / self.RPM_POWER
        load_factor = self.throttle * rpm_load

        if load_factor < 0.3:
            temp_target = self.TEMP_IDLE
        else:
            temp_target = self.TEMP_IDLE + (self.TEMP_CRUISE - self.TEMP_IDLE) * load_factor

        alpha_t  = 1.0 - math.exp(-dt / 180.0)
        last_t   = self.temp[-1]
        new_temp = last_t + alpha_t * (temp_target - last_t) + random.gauss(0, 0.15)
        new_temp = max(self.TEMP_COLD, min(self.TEMP_MAX, new_temp))
        self.temp.pop(0)
        self.temp.append(round(new_temp, 1))

    def _simulate_voltage(self) -> None:
        """Tensão do sistema: alternador 13.8–14.4 V em carga."""
        if self.rpm > 2_500:
            v = self.VOLT_CRUISE + random.gauss(0, 0.05)
        elif self.rpm > self.RPM_IDLE:
            v = self.VOLT_IDLE + random.gauss(0, 0.05)
        else:
            v = self.VOLT_BATT
        self.voltage.pop(0)
        self.voltage.append(round(max(11.5, min(15.0, v)), 2))

    def _update_derived(self) -> None:
        """Torque, potência, RPM histórico e alertas de saúde."""
        self.torque   = _interp_torque(self.rpm) * self.throttle
        self.power_hp = (self.torque * self.rpm / 9549.0) * 1.341

        self.rpm_hist.pop(0)
        self.rpm_hist.append(self.rpm)

        # Alerta de motor: temperatura ou trim fora de controle
        trim_ok        = abs(self.closed_loop.fuel_trim_pct) <= 20.0
        self.motor_ok  = self.temp[-1] <= 108.0 and trim_ok
        self.lambda_ok = (not self.wideband.is_ready or
                          abs(self.closed_loop.afr_error) <= 0.5)

    def _notify_listeners(self) -> None:
        snapshot = self.data
        for cb in list(self._listeners):
            cb(snapshot)