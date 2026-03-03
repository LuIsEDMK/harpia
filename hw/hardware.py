"""
hardware.py — Camada de Abstração de Hardware (HAL)
App Carcará / Zongshen ZS200 PROMOT 5

═══════════════════════════════════════════════════════════════
  ARQUITETURA
═══════════════════════════════════════════════════════════════

  ┌─────────────────────────────────────────┐
  │            HardwareLayer                │
  │                                         │
  │  ┌────────────┐   ┌────────────────┐   │
  │  │ SerialMode │ ──│  BLEMode (BLE) │   │
  │  └────────────┘   └────────────────┘   │
  │         │                  │            │
  │         └────────┬─────────┘            │
  │                  ▼                      │
  │         ┌─────────────────┐             │
  │         │ SimulationMode  │  (fallback) │
  │         └─────────────────┘             │
  └─────────────────────────────────────────┘
             │
             ▼
       SensorReading  →  TelemetryController

═══════════════════════════════════════════════════════════════
  PROTOCOLO ESP32 esperado (Serial / BLE notify):
      Formato de texto, 1 linha por pacote, \n terminado:
      RPM:5000;AFR:13.5;TPS:78;TEMP:92;VOLT:13.8;GEAR:3\n

  OBD-II via ELM327:
      Compatível com python-obd (opcional). Descomente a
      seção OBDMode para ativar após instalar python-obd.
═══════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Callable, Dict, List, Optional

log = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════
# Estrutura de dados de sensor (imutável por frame)
# ═══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class SensorReading:
    """
    Snapshot de uma leitura de sensores.
    Todos os campos têm valores padrão seguros (motor desligado).
    """
    rpm:       float = 0.0
    afr:       float = 14.7
    tps:       float = 0.0     # Throttle Position Sensor  0–100 %
    temp:      float = 25.0    # temperatura do motor  °C
    voltage:   float = 12.6    # tensão do sistema  V
    gear:      int   = 0       # 0 = neutro
    map_kpa:   float = 101.3   # pressão no coletor  kPa  (MAP sensor)
    speed_kmh: float = 0.0     # velocidade  km/h  (VSS)
    valid:     bool  = True    # False quando o pacote veio corrompido

    @staticmethod
    def from_packet(text: str) -> "SensorReading":
        """
        Parseia um pacote de texto do ESP32.
        Formato: 'RPM:5000;AFR:13.5;TPS:78;TEMP:92;VOLT:13.8;GEAR:3'
        Campos ausentes mantêm o valor padrão.
        """
        fields: Dict[str, float] = {}
        try:
            for pair in text.strip().split(";"):
                if ":" not in pair:
                    continue
                key, val = pair.split(":", 1)
                fields[key.strip().upper()] = float(val.strip())
        except (ValueError, AttributeError):
            return SensorReading(valid=False)

        return SensorReading(
            rpm       = fields.get("RPM",  0.0),
            afr       = fields.get("AFR",  14.7),
            tps       = fields.get("TPS",  0.0),
            temp      = fields.get("TEMP", 25.0),
            voltage   = fields.get("VOLT", 12.6),
            gear      = int(fields.get("GEAR", 0)),
            map_kpa   = fields.get("MAP",  101.3),
            speed_kmh = fields.get("SPD",  0.0),
            valid     = True,
        )

    def to_command(self, fuel_trim_pct: float) -> str:
        """
        Gera o pacote de retorno para o ESP32 com a correção de injeção.
        Formato: 'TRIM:+5.2\n'
        O ESP32 usa este valor para ajustar o pulso do injetor.
        """
        sign = "+" if fuel_trim_pct >= 0 else ""
        return f"TRIM:{sign}{fuel_trim_pct:.2f}\n"


# ═══════════════════════════════════════════════════════════════════════════
# Modos de conexão
# ═══════════════════════════════════════════════════════════════════════════

class ConnectionMode(Enum):
    SIMULATION = auto()
    SERIAL     = auto()
    BLE        = auto()
    OBD        = auto()


class ConnectionState(Enum):
    DISCONNECTED = auto()
    CONNECTING   = auto()
    CONNECTED    = auto()
    ERROR        = auto()


# ═══════════════════════════════════════════════════════════════════════════
# Modo Serial  (ESP32 via USB ou adaptador Bluetooth-Serial)
# ═══════════════════════════════════════════════════════════════════════════

class SerialMode:
    """
    Lê dados do ESP32 via porta serial (USB ou HC-05/HC-06 paired).

    Instalar dependência:
        pip install pyserial

    ESP32 deve enviar pacotes a ~20 Hz:
        RPM:4500;AFR:14.2;TPS:55;TEMP:89;VOLT:14.1;GEAR:3\n
    """

    DEFAULT_BAUD: int = 115200
    READ_TIMEOUT: float = 0.1

    def __init__(self, port: str, baud: int = DEFAULT_BAUD) -> None:
        self.port   = port
        self.baud   = baud
        self._ser   = None
        self._buf   = ""

    def connect(self) -> bool:
        try:
            import serial  # type: ignore
            self._ser = serial.Serial(
                self.port,
                self.baud,
                timeout=self.READ_TIMEOUT,
            )
            log.info(f"[Serial] Conectado em {self.port} @ {self.baud} baud")
            return True
        except Exception as exc:
            log.warning(f"[Serial] Falha ao conectar: {exc}")
            return False

    def read_line(self) -> Optional[str]:
        """Retorna uma linha completa ou None se não houver dados."""
        if self._ser is None:
            return None
        try:
            raw = self._ser.readline()
            if raw:
                return raw.decode("utf-8", errors="ignore").strip()
        except Exception as exc:
            log.error(f"[Serial] Erro de leitura: {exc}")
        return None

    def write(self, text: str) -> None:
        """Envia um comando de volta ao ESP32."""
        if self._ser and self._ser.is_open:
            try:
                self._ser.write(text.encode("utf-8"))
            except Exception as exc:
                log.error(f"[Serial] Erro de escrita: {exc}")

    def disconnect(self) -> None:
        if self._ser and self._ser.is_open:
            self._ser.close()
            log.info("[Serial] Desconectado")


# ═══════════════════════════════════════════════════════════════════════════
# Modo BLE  (ESP32 com BLE notify — pilha bleak)
# ═══════════════════════════════════════════════════════════════════════════

class BLEMode:
    """
    Recebe dados do ESP32 via Bluetooth Low Energy (BLE notify).

    Instalar dependência:
        pip install bleak

    UUID do serviço e characteristic devem casar com o firmware ESP32.
    Por padrão usa o UUID genérico de Serial-over-BLE (Nordic UART Service).
    """

    # Nordic UART Service (NUS) — UUID padrão para Serial-over-BLE
    SERVICE_UUID       = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
    CHAR_TX_UUID       = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # ESP32 → App
    CHAR_RX_UUID       = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # App  → ESP32

    def __init__(self, device_name: str = "CARCARA_ESP32") -> None:
        self.device_name  = device_name
        self._client      = None
        self._loop        = None
        self._last_packet: Optional[str] = None
        self._lock        = threading.Lock()

    def connect(self) -> bool:
        """
        Tenta conectar ao dispositivo BLE em background thread.
        Retorna True se a thread foi iniciada (conexão assíncrona).
        """
        try:
            import asyncio
            import bleak  # type: ignore
            self._loop = asyncio.new_event_loop()
            t = threading.Thread(target=self._ble_thread, daemon=True)
            t.start()
            log.info(f"[BLE] Procurando '{self.device_name}'...")
            return True
        except ImportError:
            log.warning("[BLE] bleak não instalado. Execute: pip install bleak")
            return False

    def _ble_thread(self) -> None:
        import asyncio
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._ble_async())

    async def _ble_async(self) -> None:
        import bleak  # type: ignore

        devices = await bleak.BleakScanner.discover(timeout=5.0)
        target = next((d for d in devices if self.device_name in (d.name or "")), None)

        if target is None:
            log.warning(f"[BLE] Dispositivo '{self.device_name}' não encontrado")
            return

        async with bleak.BleakClient(target.address) as client:
            self._client = client
            log.info(f"[BLE] Conectado a {target.name} ({target.address})")
            await client.start_notify(self.CHAR_TX_UUID, self._on_notify)
            # Mantém conexão viva
            while client.is_connected:
                await asyncio.sleep(0.05)

    def _on_notify(self, _sender: int, data: bytearray) -> None:
        line = data.decode("utf-8", errors="ignore").strip()
        with self._lock:
            self._last_packet = line

    def read_line(self) -> Optional[str]:
        with self._lock:
            pkt = self._last_packet
            self._last_packet = None
            return pkt

    def write(self, text: str) -> None:
        """Envia correção de volta ao ESP32 (fire-and-forget)."""
        if self._client and self._loop:
            import asyncio
            future = asyncio.run_coroutine_threadsafe(
                self._client.write_gatt_char(
                    self.CHAR_RX_UUID,
                    text.encode("utf-8"),
                    response=False,
                ),
                self._loop,
            )
            try:
                future.result(timeout=0.1)
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════
# CAMADA PRINCIPAL — HardwareLayer
# ═══════════════════════════════════════════════════════════════════════════

class HardwareLayer:
    """
    Interface unificada para leitura de sensores do motor.

    Uso básico:
        hw = HardwareLayer()
        hw.connect()                     # detecta automaticamente
        reading = hw.latest_reading      # SensorReading mais recente
        hw.send_fuel_trim(+5.2)          # envia correção ao ESP32
        hw.disconnect()

    Modos:
        - SIMULATION  →  fallback automático (sem hardware)
        - SERIAL      →  USB ou BT-serial (pyserial)
        - BLE         →  Bluetooth Low Energy (bleak)

    Para forçar um modo:
        hw = HardwareLayer(mode=ConnectionMode.SERIAL, port="COM3")
        hw = HardwareLayer(mode=ConnectionMode.BLE, ble_device="CARCARA_ESP32")
    """

    SCAN_PORTS: List[str] = [
        # Windows
        "COM3", "COM4", "COM5", "COM6", "COM7", "COM8",
        # Linux / macOS
        "/dev/ttyUSB0", "/dev/ttyUSB1", "/dev/ttyACM0",
        # Android (via USB OTG)
        "/dev/ttyS0", "/dev/bus/usb/001/002",
    ]

    def __init__(
        self,
        mode: Optional[ConnectionMode] = None,
        port: Optional[str] = None,
        baud: int = 115200,
        ble_device: str = "CARCARA_ESP32",
        on_state_change: Optional[Callable[[ConnectionState], None]] = None,
    ) -> None:
        self._preferred_mode = mode
        self._port           = port
        self._baud           = baud
        self._ble_device     = ble_device
        self._on_state_change = on_state_change

        self._mode:   ConnectionMode  = ConnectionMode.SIMULATION
        self._state:  ConnectionState = ConnectionState.DISCONNECTED
        self._driver: Optional[object] = None

        self._latest: SensorReading = SensorReading()
        self._lock    = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._running = False

    # ── API pública ────────────────────────────────────────────────────────

    @property
    def mode(self) -> ConnectionMode:
        return self._mode

    @property
    def state(self) -> ConnectionState:
        return self._state

    @property
    def is_simulation(self) -> bool:
        return self._mode == ConnectionMode.SIMULATION

    @property
    def latest_reading(self) -> SensorReading:
        with self._lock:
            return self._latest

    def connect(self) -> None:
        """
        Detecta e conecta ao melhor hardware disponível.
        Operação não-bloqueante: lança thread de leitura em background.
        """
        self._set_state(ConnectionState.CONNECTING)

        if self._preferred_mode == ConnectionMode.BLE:
            driver = BLEMode(self._ble_device)
            if driver.connect():
                self._driver = driver
                self._mode   = ConnectionMode.BLE
                self._set_state(ConnectionState.CONNECTED)
                self._start_reader()
                return

        if self._preferred_mode in (ConnectionMode.SERIAL, None):
            ports = [self._port] if self._port else self.SCAN_PORTS
            for p in ports:
                if p is None:
                    continue
                driver = SerialMode(p, self._baud)
                if driver.connect():
                    self._driver = driver
                    self._mode   = ConnectionMode.SERIAL
                    self._set_state(ConnectionState.CONNECTED)
                    self._start_reader()
                    log.info(f"[HAL] Hardware serial encontrado em {p}")
                    return

        # Nenhum hardware encontrado → simulação
        log.info("[HAL] Nenhum hardware detectado — modo SIMULAÇÃO ativado")
        self._mode  = ConnectionMode.SIMULATION
        self._set_state(ConnectionState.CONNECTED)

    def disconnect(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
        if hasattr(self._driver, "disconnect"):
            self._driver.disconnect()  # type: ignore
        self._set_state(ConnectionState.DISCONNECTED)

    def send_fuel_trim(self, trim_pct: float) -> None:
        """
        Envia o percentual de correção de combustível de volta ao ESP32.
        Em modo simulação, este comando é ignorado (correção já é interna).
        """
        if self._driver is None or self.is_simulation:
            return
        if hasattr(self._driver, "write"):
            dummy = SensorReading()
            cmd = dummy.to_command(trim_pct)
            self._driver.write(cmd)  # type: ignore

    # ── Leitor em background ───────────────────────────────────────────────

    def _start_reader(self) -> None:
        self._running = True
        self._thread  = threading.Thread(
            target=self._reader_loop, daemon=True, name="HAL-Reader"
        )
        self._thread.start()

    def _reader_loop(self) -> None:
        """Lê pacotes do driver e atualiza self._latest."""
        while self._running:
            pkt: Optional[str] = None
            if hasattr(self._driver, "read_line"):
                pkt = self._driver.read_line()  # type: ignore

            if pkt:
                reading = SensorReading.from_packet(pkt)
                if reading.valid:
                    with self._lock:
                        self._latest = reading
                else:
                    log.debug(f"[HAL] Pacote inválido descartado: {pkt!r}")

            time.sleep(0.005)  # 200 Hz max pooling

    def _set_state(self, state: ConnectionState) -> None:
        self._state = state
        if self._on_state_change:
            self._on_state_change(state)


# ═══════════════════════════════════════════════════════════════════════════
# Helper: listar portas seriais disponíveis
# ═══════════════════════════════════════════════════════════════════════════

def list_serial_ports() -> List[str]:
    """Retorna lista de portas seriais disponíveis no sistema."""
    try:
        import serial.tools.list_ports  # type: ignore
        return [p.device for p in serial.tools.list_ports.comports()]
    except ImportError:
        return []


# ═══════════════════════════════════════════════════════════════════════════
# Firmware de referência para o ESP32 (documentação inline)
# ═══════════════════════════════════════════════════════════════════════════
#
#  Cole este código no Arduino IDE / PlatformIO para o ESP32:
#
#  void setup() {
#      Serial.begin(115200);
#      BLE.begin("CARCARA_ESP32");   // ou apenas Serial se usar USB
#  }
#
#  void loop() {
#      float rpm   = readRPM();      // Hall sensor no virabrequim
#      float afr   = readWideband(); // Bosch LSU 4.9 + controlador
#      float tps   = readTPS();      // 0–3.3V → 0–100%
#      float temp  = readNTC();      // NTC 10k no cabeçote
#      float volt  = readVoltage();  // divisor resistivo na bateria
#      int   gear  = estimateGear(rpm, speed);
#
#      Serial.printf(
#          "RPM:%.0f;AFR:%.2f;TPS:%.1f;TEMP:%.1f;VOLT:%.2f;GEAR:%d\n",
#          rpm, afr, tps, temp, volt, gear
#      );
#
#      // Recebe correção de fuel trim do app
#      if (Serial.available()) {
#          String cmd = Serial.readStringUntil('\n');
#          if (cmd.startsWith("TRIM:")) {
#              float trim = cmd.substring(5).toFloat();
#              applyInjectorTrim(trim);   // abre/fecha bico por ±trim%
#          }
#      }
#
#      delay(50);  // 20 Hz
#  }
#
# ═══════════════════════════════════════════════════════════════════════════
