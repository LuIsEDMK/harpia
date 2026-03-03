import kivy
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.utils import get_color_from_hex
from kivy.graphics import Color, RoundedRectangle, Line, Rectangle
from kivy.uix.widget import Widget
try:
    from core.telemetria import TargetAFRMap
except:
    pass
class InfoBox(BoxLayout):
    def __init__(self, bg_color='#1A2226', opacity=0.8, **kwargs):
        super(InfoBox, self).__init__(**kwargs)
        self.orientation = 'vertical'
        self.padding = 10
        self.spacing = 5
        self.bg_color = get_color_from_hex(bg_color)
        self.bg_color[3] = opacity

        with self.canvas.before:
            Color(*self.bg_color)
            self.rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[8])
            Color(*get_color_from_hex('#3A4246'))
            self.line = Line(rounded_rectangle=(self.pos[0], self.pos[1], self.size[0], self.size[1], 8), width=1)

        self.bind(pos=self.update_rect, size=self.update_rect)

    def update_rect(self, *args):
        self.rect.pos = self.pos
        self.rect.size = self.size
        self.line.rounded_rectangle = (self.pos[0], self.pos[1], self.size[0], self.size[1], 8)


class TitleLabel(Label):
    def __init__(self, text, subtitle="", **kwargs):
        super().__init__(**kwargs)
        self.text = f"[b][color=#F39C12]{text}[/color][/b]\n[size=12]{subtitle}[/size]"
        self.markup = True
        self.halign = 'center'
        self.size_hint_y = None
        self.height = 50


# --- Gráficos Nativos ---

class NativeLineChart(Widget):
    def __init__(self, data=None, line_color='#FFFFFF', **kwargs):
        super().__init__(**kwargs)
        self.data = data or []
        self.line_color = get_color_from_hex(line_color)
        self.bind(pos=self.draw_chart, size=self.draw_chart)

    def draw_chart(self, *args):
        self.canvas.clear()
        if not self.data: return
        max_val, min_val = max(self.data), min(self.data)
        range_val = max_val - min_val if max_val != min_val else 1
        points = []
        step_x = self.width / (len(self.data) - 1) if len(self.data) > 1 else self.width

        for i, val in enumerate(self.data):
            x = self.x + (i * step_x)
            norm_y = (val - min_val) / range_val
            y = self.y + (norm_y * self.height * 0.8) + (self.height * 0.1)
            points.extend([x, y])

        with self.canvas:
            Color(*self.line_color)
            Line(points=points, width=2)


class NativeBarChart(Widget):
    def __init__(self, data=None, bar_color='#FFFFFF', **kwargs):
        super().__init__(**kwargs)
        self.data = data or []
        self.bar_color = get_color_from_hex(bar_color)
        self.bind(pos=self.draw_chart, size=self.draw_chart)

    def draw_chart(self, *args):
        self.canvas.clear()
        if not self.data: return
        max_val = max(self.data)
        range_val = max_val if max_val != 0 else 1
        num_bars = len(self.data)
        bar_width = (self.width / num_bars) * 0.8
        spacing = (self.width / num_bars) * 0.2

        with self.canvas:
            Color(*self.bar_color)
            for i, val in enumerate(self.data):
                h = (val / range_val) * self.height * 0.9
                x = self.x + (i * (bar_width + spacing)) + (spacing / 2)
                Rectangle(pos=(x, self.y), size=(bar_width, max(h, 2)))


class SpeedoMeterArc(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.angle = 0   # 0–280, atualizado pelo TelemetryController
        self.bind(pos=self.draw_arc, size=self.draw_arc)

    def draw_arc(self, *args):
        self.canvas.clear()
        cx, cy = self.center_x, self.center_y
        r = min(self.width, self.height) / 2.2
        end_angle = -140 + self.angle   # mapeia 0–280 sobre o arco
        with self.canvas:
            # Trilha de fundo
            Color(0.2, 0.2, 0.2, 1)
            Line(circle=(cx, cy, r, -140, 140), width=4)
            # Arco dinâmico: ciano (baixa velocidade) → laranja (alta)
            t = self.angle / 280.0
            arc_color = (
                1 - t,                     # R
                0.8 * (1 - t) + 0.6 * t,  # G
                (1 - t),                   # B
                1
            )
            Color(*arc_color)
            Line(circle=(cx, cy, r, -140, end_angle), width=6)


# ─────────────────────────────────────────────────────────────────────────
# GRADE INTERATIVA — AFR Target Map 5×5
# ─────────────────────────────────────────────────────────────────────────

class TargetMapGrid(BoxLayout):
    """
    Grade 5×5 interativa onde cada célula exibe o AFR alvo
    e pode ser tocada para incrementar/decrementar o valor.
    As alterações são empurradas ao vivo para o TargetAFRMap do telemetria.
    """

    # Dezis estéticos das zonas
    _RPM_LABELS  = ["IDLE", "BAIXO", "MÉDIO", "ALTO", "WOT"]
    _LOAD_LABELS = ["DECEL", "LEVE", "CRUISE", "FORTE", "PLENA"]

    # Limites de ajuste por toque
    AFR_MIN = 12.0
    AFR_MAX = 16.0
    AFR_STEP = 0.1

    def __init__(self, target_map: TargetAFRMap, **kwargs):
        super().__init__(orientation='vertical', spacing=2, **kwargs)
        self._map = target_map
        self._cells = []   # lista 2D [load_row][rpm_col]
        self._build()

    def _build(self):
        if self._map is None:
            return
        # Cabeçalho de colunas (RPM zones)
        header = GridLayout(cols=6, size_hint_y=None, height=22, spacing=2)
        header.add_widget(Label(text="CARGA\u27a1RPM", font_size=8,
                                color=get_color_from_hex('#888888')))
        for lbl in self._RPM_LABELS:
            header.add_widget(Label(text=lbl, font_size=8, bold=True,
                                    color=get_color_from_hex('#F39C12')))
        self.add_widget(header)

        # Grade de células
        for row_i, load_lbl in enumerate(self._LOAD_LABELS):
            row_cells = []
            row = GridLayout(cols=6, spacing=2)
            # Label da linha (zona de carga)
            row.add_widget(Label(text=load_lbl, font_size=8,
                                 color=get_color_from_hex('#888888')))
            for col_i in range(5):
                val = self._map._TABLE[row_i][col_i]
                cell = Button(
                    text=f"{val:.1f}",
                    font_size=11,
                    bold=True,
                    background_normal='',
                    background_color=self._afr_color(val),
                    color=get_color_from_hex('#FFFFFF'),
                )
                # Captura row_i/col_i no closure
                cell.bind(on_press=self._make_handler(row_i, col_i))
                row.add_widget(cell)
                row_cells.append(cell)
            self._cells.append(row_cells)
            self.add_widget(row)

    def _make_handler(self, row_i, col_i):
        def handler(btn):
            # Cada toque incrementa +0.1; passa de AFR_MAX volta ao AFR_MIN
            current = self._map._TABLE[row_i][col_i]
            new_val = round(current + self.AFR_STEP, 1)
            if new_val > self.AFR_MAX:
                new_val = self.AFR_MIN
            self._map._TABLE[row_i][col_i] = new_val
            btn.text = f"{new_val:.1f}"
            btn.background_color = self._afr_color(new_val)
        return handler

    @staticmethod
    def _afr_color(afr: float):
        """Verde = estequiométrico, vermelho = pobre, azul = rica."""
        diff = afr - 14.7
        if diff > 0.5:    # pobre
            r, g, b = 0.8, 0.3, 0.1
        elif diff < -0.5: # rica
            r, g, b = 0.1, 0.4, 0.9
        else:             # OK
            r, g, b = 0.1, 0.6, 0.3
        intensity = min(1.0, abs(diff) / 1.5)
        # Mistura com cinza escuro
        base = 0.15
        return (base + r * intensity, base + g * intensity,
                base + b * intensity, 1.0)


