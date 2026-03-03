import kivy
from kivy.app import App
from kivy.core.window import Window
from kivy.utils import get_color_from_hex
from ui.dashboard import CarcaraDashboard

Window.size = (1200, 600)
Window.clearcolor = get_color_from_hex('#111315')

class CarcaraApp(App):
    def build(self):
        return CarcaraDashboard()

if __name__ == '__main__':
    CarcaraApp().run()
