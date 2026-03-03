import kivy
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.utils import get_color_from_hex
from ui.widgets import InfoBox, TitleLabel, NativeLineChart, NativeBarChart, SpeedoMeterArc, TargetMapGrid
from core.telemetria import TelemetryController

class CarcaraDashboard(FloatLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        main_grid = GridLayout(cols=3, spacing=20, padding=20, size_hint=(1, 1))

        # ── COLUNA 1: ASFALTO ──────────────────────────────────────────
        col_asfalto = BoxLayout(orientation='vertical', spacing=10)
        col_asfalto.add_widget(TitleLabel("MODO ASFALTO", "RIDING DASHBOARD"))

        speedo_panel = FloatLayout()
        self.speedo_arc = SpeedoMeterArc(size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        speedo_panel.add_widget(self.speedo_arc)

        speed_texts = BoxLayout(orientation='vertical', size_hint=(0.6, 0.6),
                                pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.lbl_gear  = Label(text="1ª", font_size=26, bold=True, color=get_color_from_hex('#F39C12'))
        self.lbl_speed = Label(text="0",  font_size=72, bold=True)
        self.lbl_rpm   = Label(text="1400 RPM", font_size=13, color=get_color_from_hex('#00FFFF'))
        speed_texts.add_widget(self.lbl_gear)
        speed_texts.add_widget(self.lbl_speed)
        speed_texts.add_widget(Label(text="KM/H", font_size=14, color=get_color_from_hex('#AAAAAA')))
        speed_texts.add_widget(self.lbl_rpm)
        speedo_panel.add_widget(speed_texts)
        col_asfalto.add_widget(speedo_panel)

        alerts_box = InfoBox(size_hint_y=0.30)
        alerts_box.add_widget(
            Label(text="[b][color=#F39C12]ZS200 PROMOT 5 — STATUS[/color][/b]", markup=True, halign='left',
                  text_size=(None, None)))
        self.lbl_motor   = Label(text="MOTOR: [color=#2ECC71]OK[/color]",        markup=True)
        self.lbl_lambda  = Label(text="LAMBDA: [color=#2ECC71]NORMAL[/color]",   markup=True)
        self.lbl_torque  = Label(text="TORQUE: 0.0 Nm",  color=get_color_from_hex('#AAAAAA'))
        self.lbl_power   = Label(text="POTÊNCIA: 0.0 HP", color=get_color_from_hex('#AAAAAA'))
        alerts_box.add_widget(self.lbl_motor)
        alerts_box.add_widget(self.lbl_lambda)
        alerts_box.add_widget(self.lbl_torque)
        alerts_box.add_widget(self.lbl_power)
        col_asfalto.add_widget(alerts_box)
        main_grid.add_widget(col_asfalto)

        # ── COLUNA 2: GARAGEM ──────────────────────────────────────────
        col_garagem = BoxLayout(orientation='vertical', spacing=10)
        col_garagem.add_widget(TitleLabel("MODO GARAGEM", "PROFISSIONAL DE TELEMETRIA"))

        # Dados iniciais (20 amostras em branco) – serão substituídos pelo controller
        blank = [0.0] * TelemetryController.HISTORY_LEN

        def criar_bloco_grafico(titulo, data, color, chart_class):
            box = InfoBox(size_hint_y=0.25)
            box.add_widget(
                Label(text=titulo, font_size=10, color=get_color_from_hex('#AAAAAA'),
                      size_hint_y=0.2, halign='left'))
            if chart_class == NativeLineChart:
                chart = NativeLineChart(data=list(data), line_color=color)
            else:
                chart = NativeBarChart(data=list(data), bar_color=color)
            box.add_widget(chart)
            return box, chart

        box_afr,  self.chart_afr  = criar_bloco_grafico("AFR – MISTURA AR/COMBUSTÍVEL",  blank, '#00FFFF', NativeLineChart)
        box_temp, self.chart_temp = criar_bloco_grafico("TEMPERATURA DO MOTOR (°C)",      blank, '#F39C12', NativeLineChart)
        box_volt, self.chart_volt = criar_bloco_grafico("TENSÃO DO SISTEMA (V)",          blank, '#2ECC71', NativeBarChart)
        box_trim, self.chart_trim = criar_bloco_grafico("FUEL TRIM % (closed-loop)",      blank, '#F97316', NativeLineChart)

        col_garagem.add_widget(box_afr)
        col_garagem.add_widget(box_temp)
        col_garagem.add_widget(box_volt)
        col_garagem.add_widget(box_trim)
        main_grid.add_widget(col_garagem)

        # ── COLUNA 3: HACKER ───────────────────────────────────────────
        col_hacker = BoxLayout(orientation='vertical', spacing=8)
        col_hacker.add_widget(TitleLabel("MODO HACKER", "CLOSED-LOOP AUTO-TUNE"))

        # ── Status do hardware (modo de conexão) ──
        self.lbl_hw_mode = Label(
            text="[b]FONTE:[/b] SIMULAÇÃO",
            markup=True, font_size=9,
            color=get_color_from_hex('#555555'),
            size_hint_y=None, height=16,
        )
        col_hacker.add_widget(self.lbl_hw_mode)

        # ── Painel de Status do Closed-Loop ──────────────────
        cl_box = InfoBox(size_hint_y=0.20, bg_color='#0D1F0D')
        cl_box.add_widget(Label(
            text="[b][color=#00FF00]► CLOSED-LOOP ATIVO[/color][/b]",
            markup=True, font_size=11, size_hint_y=None, height=20))
        self.lbl_cl_status    = Label(text="AGUARDANDO SENSOR...", font_size=10,
                                      color=get_color_from_hex('#AAAAAA'),
                                      halign='left')
        self.lbl_cl_direction = Label(text="◆ ESTÁVEL", font_size=11, bold=True,
                                      color=get_color_from_hex('#F97316'))
        self.lbl_cl_status.bind(size=self.lbl_cl_status.setter('text_size'))
        cl_box.add_widget(self.lbl_cl_status)
        cl_box.add_widget(self.lbl_cl_direction)
        col_hacker.add_widget(cl_box)

        # ── Terminal ECU ao vivo ─────────────────────────
        terminal_box = InfoBox(size_hint_y=0.45)
        terminal_box.add_widget(Label(
            text="[b][color=#00FF00]TERMINAL ECU — ZS200[/color][/b]",
            markup=True, font_size=11, size_hint_y=None, height=22))
        self.lbl_terminal = Label(
            text="Aguardando dados...",
            font_size=10,
            color=get_color_from_hex('#00FF00'),
            halign='left',
            valign='top',
            markup=True,
        )
        self.lbl_terminal.bind(size=self.lbl_terminal.setter('text_size'))
        terminal_box.add_widget(self.lbl_terminal)
        col_hacker.add_widget(terminal_box)

        # ── Mapa de AFR Alvo Interativo ──────────────────────────────────
        map_header_box = InfoBox(size_hint_y=None, height=20)
        map_header_box.add_widget(Label(
            text="[b][color=#F39C12]TARGET AFR MAP[/color]  (toque p/ ajustar)[/b]",
            markup=True, font_size=9))
        col_hacker.add_widget(map_header_box)

        # Criado com target_map=None; será ligado ao controller logo abaixo
        self.target_map_grid = TargetMapGrid(
            target_map=None,
            size_hint_y=0.38,
        )
        col_hacker.add_widget(self.target_map_grid)

        flash_btn = Button(text="FLASH ECU", font_size=20, bold=True, size_hint_y=0.10,
                           background_normal='', background_color=get_color_from_hex('#34495E'),
                           color=get_color_from_hex('#FFFFFF'))
        col_hacker.add_widget(flash_btn)
        main_grid.add_widget(col_hacker)
        self.add_widget(main_grid)

        # ── TELEMETRIA ─────────────────────────────────────────────────
        self.telemetry = TelemetryController()
        self.telemetry.add_listener(self.on_telemetry_update)
        # Liga o TargetMapGrid ao target_map real do controller
        self.target_map_grid._map = self.telemetry.target_map
        self.target_map_grid._cells.clear()
        self.target_map_grid.clear_widgets()
        self.target_map_grid._build()   # reconstrói com o mapa real
        self.telemetry.start()

    def on_telemetry_update(self, data):
        """Chamado pelo TelemetryController a cada tick (20 Hz)."""
        # ── Velocímetro ────────────────────────────────────────────────
        self.lbl_speed.text   = str(data['speed'])
        self.lbl_gear.text    = f"{data['gear']}ª"
        self.lbl_rpm.text     = f"{data['rpm']:,} RPM".replace(',', '.')
        self.speedo_arc.angle = data['rpm_angle']
        self.speedo_arc.draw_arc()

        # ── Gráficos ───────────────────────────────────────────────────
        self.chart_afr.data  = list(data['afr'])
        self.chart_temp.data = list(data['temp'])
        self.chart_volt.data = list(data['voltage'])
        # Fuel Trim: deslocado em +25 para centralizar o zero no meio do gráfico
        self.chart_trim.data = [v + 25.0 for v in data['correction_log']]
        self.chart_afr.draw_chart()
        self.chart_temp.draw_chart()
        self.chart_volt.draw_chart()
        self.chart_trim.draw_chart()

        # ── Alertas de saúde ───────────────────────────────────────────
        motor_c  = '#2ECC71' if data['motor_ok']  else '#E74C3C'
        motor_s  = 'OK'      if data['motor_ok']  else 'ALERTA!'
        lambda_c = '#2ECC71' if data['lambda_ok'] else '#F39C12'
        lambda_s = 'NORMAL'  if data['lambda_ok'] else 'FORA DA FAIXA'
        self.lbl_motor.text  = f"MOTOR: [color={motor_c}]{motor_s}[/color]"
        self.lbl_lambda.text = f"LAMBDA: [color={lambda_c}]{lambda_s}[/color]"
        self.lbl_torque.text = f"TORQUE: {data['torque']:.1f} Nm"
        self.lbl_power.text  = f"POTÊNCIA: {data['power_hp']:.1f} HP"

        # ── Status Closed-Loop ──────────────────────────────────────────
        self.lbl_cl_status.text = data['cl_status']
        dir_color = '#2ECC71' if 'IDEAL' in data['cl_status'] else '#F97316'
        self.lbl_cl_direction.text = f"[color={dir_color}]{data['cl_direction']}[/color]"
        self.lbl_cl_direction.markup = True

        # ── Modo de hardware ─────────────────────────────────────────
        hw = data.get('hw_mode', 'SIMULAÇÃO')
        hw_col = '#2ECC71' if hw != 'SIMULAÇÃO' else '#555555'
        self.lbl_hw_mode.text = f"[b]FONTE:[/b] [color={hw_col}]{hw}[/color]"

        # ── Terminal ECU ───────────────────────────────────────────────
        trim      = data['fuel_trim_pct']
        trim_sign = '+' if trim >= 0 else ''
        trim_col  = '#E74C3C' if abs(trim) > 15 else ('#F39C12' if abs(trim) > 8 else '#2ECC71')
        sensor_s  = '[color=#2ECC71]PRONTO[/color]' if data['sensor_ready'] \
                    else '[color=#F39C12]AQUECENDO...[/color]'
        afr_err   = data['afr_error']
        err_col   = '#2ECC71' if abs(afr_err) < 0.1 else ('#F39C12' if abs(afr_err) < 0.5 else '#E74C3C')

        self.lbl_terminal.text = (
            f"[color=#336633]─── ZS200 CLOSED-LOOP ───[/color]\n"
            f"SONDA    : {sensor_s}\n"
            f"AFR REAL : [b]{data['afr_real']:.2f}[/b]  |  ALVO: {data['afr_target']:.2f}\n"
            f"ERRO AFR : [color={err_col}]{afr_err:+.3f}[/color]\n"
            f"FUEL TRIM: [b][color={trim_col}]{trim_sign}{trim:.1f}%[/color][/b]\n"
            f"BICO INJ : {data['injector_pw_ms']:.2f} ms\n"
            f"[color=#336633]──────────────────────[/color]\n"
            f"RPM    : {data['rpm']:,}  |  {data['gear']}ª\n".replace(',', '.') +
            f"SPEED  : {data['speed']:>3} km/h\n"
            f"TEMP   : {data['temp'][-1]:.1f} °C\n"
            f"THROTT : {data['throttle']:.1f}%\n"
            f"POT    : {data['power_hp']:.1f} HP  |  {data['torque']:.1f} Nm"
        )


