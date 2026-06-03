import sys
import importlib
import importlib.util
import pkgutil

# ======================= وصله‌های سازگاری با PyInstaller =======================
for imp in sys.meta_path:
    if hasattr(imp, 'find_spec'):
        if not hasattr(imp, 'load_module'):
            def _make_load_module(importer):
                def load_module(self, fullname):
                    spec = self.find_spec(fullname)
                    if spec is None:
                        raise ImportError(f"No module named '{fullname}'")
                    module = importlib.util.module_from_spec(spec)
                    sys.modules[fullname] = module
                    try:
                        spec.loader.exec_module(module)
                    except Exception:
                        if fullname in sys.modules:
                            del sys.modules[fullname]
                        raise
                    return module
                return load_module
            imp.load_module = _make_load_module(imp).__get__(imp)

        if not hasattr(imp, 'find_module'):
            def _make_find_module(importer):
                def find_module(self, fullname, path=None):
                    spec = self.find_spec(fullname, path)
                    return self if spec is not None else None
                return find_module
            imp.find_module = _make_find_module(imp).__get__(imp)

if hasattr(importlib, 'find_loader'):
    _original_find_loader = importlib.find_loader
    def safe_find_loader(name, path=None):
        loader = _original_find_loader(name, path)
        if loader is None:
            raise ImportError(f"Loader for module '{name}' not found (frozen)")
        return loader
    importlib.find_loader = safe_find_loader

_original_get_loader = pkgutil.get_loader
def safe_get_loader(name, path=None):
    loader = _original_get_loader(name, path)
    if loader is None:
        raise ImportError(f"Loader for module '{name}' not found (pkgutil)")
    return loader
pkgutil.get_loader = safe_get_loader

import random
import webbrowser
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.metrics import dp
from kivy.clock import Clock
from kivy.uix.textinput import TextInput
from kivy.utils import get_color_from_hex

# KivyMD imports (version 1.2.0 compatible)
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDRaisedButton, MDFlatButton
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.label import MDLabel, MDIcon
from kivymd.uix.list import OneLineListItem
from kivymd.uix.list import OneLineAvatarIconListItem, IconLeftWidget
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.textfield import MDTextField
from kivymd.uix.screen import MDScreen
from kivymd.theming import ThemeManager
from kivy.core.text import LabelBase

import arabic_reshaper
from bidi.algorithm import get_display


# ----------------------------------------------------------------------
# توابع کمکی
# ----------------------------------------------------------------------
import sys, os

def resource_path(relative_path):
    """اگر برنامه فریز (exe) شده باشد، مسیر منابع را از sys._MEIPASS می‌گیرد،
    در غیر این صورت از مسیر جاری."""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def apply_persian_font(md_textfield):
    """فونت فارسی و راست‌چینی را روی TextInput درونی اعمال می‌کند."""
    for child in md_textfield.walk(restrict=True):
        if isinstance(child, TextInput):
            child.font_name = 'PersianFont'
            child.halign = 'right'
            break


def reshape_text(text):
    if not text:
        return text
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def get_role_display(role):
    """برگرداندن نام فارسی نقش"""
    role_names = {
        'mafia': 'مافیا',
        'detective': 'کارآگاه',
        'doctor': 'دکتر',
        'villager': 'شهروند',
        'joker': 'جوکر'
    }
    return role_names.get(role, role)


# ----------------------------------------------------------------------
# منطق بازی
# ----------------------------------------------------------------------
class Player:
    def __init__(self, name, role, player_id):
        self.id = player_id
        self.name = name
        self.role = role
        self.alive = True
        self.votes_against = 0
        self.protected = False

    def reset_votes(self):
        self.votes_against = 0


class GameEngine:
    def __init__(self, num_players=12):
        self.num_players = num_players
        self.players = []
        self.mafia_players = []
        self.citizen_players = []
        self.phase = "day"
        self.round_number = 1
        self.game_over = False
        self.winner = None
        self.night_kill = None
        self.doctor_save = None
        self.detective_check = None
        self.init_roles()

    def init_roles(self):
        if self.num_players >= 12:
            mafia_count = 3
        elif self.num_players >= 8:
            mafia_count = 2
        else:
            mafia_count = 1

        detective_count = 1
        doctor_count = 1
        joker_count = 1 if self.num_players >= 8 else 0
        villager_count = self.num_players - mafia_count - detective_count - doctor_count - joker_count

        roles = ['mafia'] * mafia_count + \
                ['detective'] * detective_count + \
                ['doctor'] * doctor_count + \
                ['joker'] * joker_count + \
                ['villager'] * villager_count
        random.shuffle(roles)

        for i, role in enumerate(roles):
            player = Player(f"بازیکن {i + 1}", role, i)
            self.players.append(player)
            if role == 'mafia':
                self.mafia_players.append(player)
            else:
                self.citizen_players.append(player)

    def get_alive_players(self):
        return [p for p in self.players if p.alive]

    def get_alive_mafia(self):
        return [p for p in self.mafia_players if p.alive]

    def get_alive_citizens(self):
        return [p for p in self.citizen_players if p.alive]

    def check_win_condition(self):
        alive_mafia = len(self.get_alive_mafia())
        alive_citizens = len(self.get_alive_citizens())
        if alive_mafia == 0:
            self.game_over = True
            self.winner = "شهروندان"
        elif alive_mafia >= alive_citizens:
            self.game_over = True
            self.winner = "مافیا"

    def night_phase(self, mafia_target, doctor_target, detective_target):
        """اجرای فاز شب"""
        if self.phase != "night" or self.game_over:
            return None

        self.night_kill = mafia_target
        self.doctor_save = doctor_target

        # محافظت دکتر
        if doctor_target is not None:
            for p in self.players:
                if p.id == doctor_target:
                    p.protected = True

        # اقدام مافیا
        if mafia_target is not None:
            target = next((p for p in self.players if p.id == mafia_target), None)
            if target and not target.protected:
                target.alive = False

        # استعلام کارآگاه
        result = None
        if detective_target is not None:
            target = next((p for p in self.players if p.id == detective_target), None)
            if target:
                result = (target.role == 'mafia')

        # پاک‌سازی محافظت‌ها
        for p in self.players:
            p.protected = False

        self.phase = "day"
        self.round_number += 1       # افزایش راند پس از پایان شب
        self.check_win_condition()
        return result

    def day_vote(self, vote_counts):
        """رأی‌گیری روز: vote_counts = {player_id: num_votes}"""
        if self.phase != "day" or self.game_over:
            return None

        if not vote_counts:
            self.phase = "night"
            # راند اینجا افزایش نمی‌یابد؛ در شب افزایش می‌یابد
            return None

        max_votes = max(vote_counts.values())
        candidates = [pid for pid, count in vote_counts.items() if count == max_votes]

        eliminated_id = candidates[0] if len(candidates) == 1 else None
        if eliminated_id is not None:
            for p in self.players:
                if p.id == eliminated_id:
                    p.alive = False
                    if p.role == 'joker':
                        self.game_over = True
                        self.winner = "جوکر"
                    break

        self.check_win_condition()
        self.phase = "night"
        # راند افزایش نمی‌یابد
        return eliminated_id


# ----------------------------------------------------------------------
# رابط کاربری
# ----------------------------------------------------------------------
class WelcomeScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.name = 'welcome'

        layout = MDBoxLayout(orientation='vertical', padding=dp(30), spacing=dp(20),
                             md_bg_color=(0.1, 0.1, 0.18, 1))

        title = MDLabel(
            text=reshape_text("🎭 مافیا: بازی استنتاج"),
            halign="center",
            font_style="H4",
            theme_text_color="Custom",
            text_color=(0.91, 0.27, 0.38, 1),
        )
        desc = MDLabel(
            text=reshape_text("شهروندان در مقابل مافیا!\nچه کسی پیروز می‌شود؟"),
            halign="center",
            theme_text_color="Secondary"
        )
        start_btn = MDRaisedButton(
            text=reshape_text("شروع بازی جدید"),
            font_size=dp(18),
            size_hint=(0.7, None),
            height=dp(55),
            pos_hint={'center_x': 0.5},
            md_bg_color=(0.33, 0.21, 0.51, 1),
            on_release=self.start_game
        )
        exit_btn = MDFlatButton(
            text=reshape_text("خروج"),
            size_hint=(0.4, None),
            height=dp(40),
            pos_hint={'center_x': 0.5},
            theme_text_color="Custom",
            text_color=(0.7, 0.7, 0.7, 1),
            on_release=lambda x: App.get_running_app().stop()
        )

        # فوتر با اسم و لینک گیت‌هاب
        footer = MDBoxLayout(
            orientation='vertical',
            size_hint_y=None,
            height=dp(80),
            padding=dp(10),
            md_bg_color=(0.05, 0.05, 0.1, 1)
        )
        name_label = MDLabel(
            text=reshape_text("سبحان مرادی"),
            halign="center",
            font_style="Caption",
            theme_text_color="Secondary"
        )
        gh_label = MDLabel(
            text="[ref=link]GitHub[/ref]",
            markup=True,
            halign="center",
            font_style="Caption",
            theme_text_color="Custom",
            text_color=(0.4, 0.7, 1, 1)
        )
        gh_label.bind(on_ref_press=self.open_github)

        footer.add_widget(name_label)
        footer.add_widget(gh_label)

        layout.add_widget(title)
        layout.add_widget(desc)
        layout.add_widget(BoxLayout(size_hint_y=0.2))  # فاصله‌دهنده
        layout.add_widget(start_btn)
        layout.add_widget(exit_btn)
        layout.add_widget(footer)          # این خط اضافه شد
        self.add_widget(layout)

    def open_github(self, instance, ref):
        if ref == "link":
            webbrowser.open("https://github.com/ImSobhanMoradi")

    def show_message(self, msg):
        """نمایش پیام به صورت کارت موقت در پایین صفحه"""
        card = MDCard(
            size_hint=(0.8, None),
            height="50dp",
            pos_hint={'center_x': 0.5, 'y': 0.1},
            padding="10dp",
            radius=[10],
            elevation=3,
            md_bg_color=(0.15, 0.15, 0.15, 1)
        )
        label = MDLabel(
            text=reshape_text(msg),
            font_name='PersianFont',
            halign='center',
            theme_text_color="Custom",
            text_color=(1, 1, 1, 1)
        )
        card.add_widget(label)
        self.add_widget(card)
        Clock.schedule_once(lambda dt: self.remove_widget(card), 2)

    def start_game(self, instance):
        content = NumPlayersContent()
        self.dialog = MDDialog(
            title=reshape_text("تعداد بازیکنان"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(
                    text=reshape_text("انصراف"),
                    on_release=lambda x: self.dialog.dismiss()
                ),
                MDRaisedButton(
                    text=reshape_text("شروع"),
                    on_release=lambda x: self.confirm_start()
                ),
            ],
        )
        self.dialog.open()

    def confirm_start(self):
        try:
            num = int(self.dialog.content_cls.num_input.text)
            if 5 <= num <= 20:
                self.dialog.dismiss()
                app = MDApp.get_running_app()
                app.game_engine = GameEngine(num)
                self.manager.current = 'role_reveal'
            else:
                self.show_message("تعداد باید بین 5 تا 20 باشد")
        except:
            self.show_message("لطفاً یک عدد معتبر وارد کنید")


class NumPlayersContent(MDBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation='vertical', padding=dp(10))
        self.num_input = MDTextField(
            hint_text=" ",  # موقتاً خالی
            input_filter="int",
            max_text_length=2,
            size_hint_x=1,
            font_name='PersianFont',
            halign='right'
        )
        self.add_widget(self.num_input)
        apply_persian_font(self.num_input)


class RoleRevealScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.name = 'role_reveal'
        self.current_player_index = 0
        self.build_ui()

    def build_ui(self):
        layout = MDBoxLayout(orientation='vertical', padding=dp(30), spacing=dp(20))
        self.message_label = MDLabel(
            text=reshape_text("گوشی را به بازیکن بعدی بدهید"),
            halign="center",
            theme_text_color="Secondary"
        )
        self.role_label = MDLabel(
            text=reshape_text(""),
            halign="center",
            font_style="H5",
            theme_text_color="Custom",
            text_color=(1, 1, 1, 1)
        )
        self.icon_label = MDLabel(
            text=reshape_text(""),
            halign="center",
            font_style="H1"
        )
        self.next_btn = MDRaisedButton(
            text=reshape_text("نمایش نقش بعدی"),
            size_hint=(0.6, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            md_bg_color=(0.33, 0.21, 0.51, 1),
            on_release=self.show_next_role
        )
        layout.add_widget(self.message_label)
        layout.add_widget(self.role_label)
        layout.add_widget(self.icon_label)
        layout.add_widget(self.next_btn)
        self.add_widget(layout)

    def on_enter(self):
        self.current_player_index = 0
        self.show_next_role()

    def show_next_role(self, *args):
        app = MDApp.get_running_app()
        players = app.game_engine.players
        if self.current_player_index < len(players):
            player = players[self.current_player_index]
            role = player.role
            icons = {
                'mafia': '🕵️',
                'detective': '🔍',
                'doctor': '💉',
                'villager': '👤',
                'joker': '🃏'
            }
            colors = {
                'mafia': (0.91, 0.27, 0.38, 1),
                'detective': (0, 0.71, 0.85, 1),
                'doctor': (0.2, 0.8, 0.2, 1),
                'villager': (0.7, 0.7, 0.7, 1),
                'joker': (0.93, 0.54, 0.0, 1)
            }
            role_names = {
                'mafia': 'مافیا',
                'detective': 'کارآگاه',
                'doctor': 'دکتر',
                'villager': 'شهروند',
                'joker': 'جوکر'
            }
            self.icon_label.text = icons.get(role, '❓')
            self.role_label.text = reshape_text(f"{player.name}\nنقش شما: {role_names.get(role, role)}")
            self.role_label.text_color = colors.get(role, (1, 1, 1, 1))
            self.next_btn.text = reshape_text("نقش بعدی") if self.current_player_index < len(
                players) - 1 else reshape_text("ورود به بازی")
            self.current_player_index += 1
        else:
            self.manager.current = 'name_players'


class NamePlayersScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.name = 'name_players'
        self.build_ui()

    def build_ui(self):
        layout = MDBoxLayout(orientation='vertical', padding=dp(20), spacing=dp(10))
        title = MDLabel(
            text=reshape_text("نام بازیکنان را ویرایش کنید"),
            halign="center",
            font_style="H4"
        )
        scroll = ScrollView()
        self.players_box = MDBoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None
        )
        self.players_box.bind(minimum_height=self.players_box.setter('height'))
        scroll.add_widget(self.players_box)

        start_btn = MDRaisedButton(
            text=reshape_text("شروع بازی"),
            size_hint=(0.5, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            md_bg_color=(0.2, 0.7, 0.2, 1),
            on_release=self.start_game
        )
        layout.add_widget(scroll)
        layout.add_widget(start_btn)
        self.add_widget(layout)

    def on_enter(self):
        self.populate_players()

    def populate_players(self):
        self.players_box.clear_widgets()
        app = MDApp.get_running_app()
        players = app.game_engine.players

        for player in players:
            row = MDBoxLayout(
                orientation='horizontal',
                size_hint_y=None,
                height=dp(55),
                spacing=dp(10)
            )
            info_label = MDLabel(
                text=reshape_text(f"{player.name} ({get_role_display(player.role)})"),
                font_name='PersianFont',
                halign='right',
                size_hint_x=0.7
            )
            edit_btn = MDFlatButton(
                text=reshape_text("ویرایش"),
                size_hint_x=0.3,
                on_release=lambda x, p=player: self.show_edit_dialog(p)
            )
            row.add_widget(info_label)
            row.add_widget(edit_btn)
            self.players_box.add_widget(row)

    def show_edit_dialog(self, player):
        content = MDBoxLayout(orientation='vertical', spacing=dp(10), padding=dp(10))

        # پیش‌نمایش
        preview = MDLabel(
            text=reshape_text(player.name),  # نمایش بازچینی‌شده
            font_name='PersianFont',
            halign='right',
            theme_text_color="Secondary"
        )
        content.add_widget(preview)

        # فیلد ورودی خام
        txt_input = TextInput(
            text=player.name,  # متن خام
            font_name='PersianFont',
            halign='right',
            multiline=False,
            foreground_color=(1, 1, 1, 1),
            background_color=(0.15, 0.15, 0.15, 1),
            cursor_color=(1, 1, 1, 1),
            padding=dp(10),
            size_hint_y=None,
            height=dp(50)
        )

        # بروزرسانی پیش‌نمایش با تغییر فیلد
        def update_preview(instance, value):
            preview.text = reshape_text(value)

        txt_input.bind(text=update_preview)

        content.add_widget(txt_input)

        dialog = MDDialog(
            title=reshape_text(f"ویرایش نام {reshape_text(player.name)}"),
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(
                    text=reshape_text("انصراف"),
                    on_release=lambda x: dialog.dismiss()
                ),
                MDRaisedButton(
                    text=reshape_text("ذخیره"),
                    on_release=lambda x: self.save_name(player, txt_input, dialog)
                ),
            ],
        )
        dialog.open()

    def save_name(self, player, txt_input, dialog):
        new_name = txt_input.text.strip()
        if new_name:
            player.name = new_name  # ذخیرهٔ نام خام
        dialog.dismiss()
        self.populate_players()

    def start_game(self, instance):
        self.manager.current = 'game_play'


class GamePlayScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.name = 'game_play'

        layout = MDBoxLayout(orientation='vertical', padding=dp(20), spacing=dp(20))

        self.status_label = MDLabel(
            text=reshape_text(""),
            halign="center",
            font_style="H6",
            theme_text_color="Custom",
            text_color=(0.9, 0.9, 0.9, 1)
        )

        # لیست بازیکنان زنده
        self.players_list = MDLabel(
            text=reshape_text(""),
            halign="right",
            font_style="Body1",
            size_hint_y=None,
            height=0
        )
        self.players_list.bind(
            texture_size=lambda instance, value: setattr(instance, 'height', value[1] + dp(20))
        )
        scroll = ScrollView()
        scroll.add_widget(self.players_list)

        # دکمهٔ پیشروی فاز
        self.action_btn = MDRaisedButton(
            text=reshape_text(""),
            size_hint=(0.8, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            md_bg_color=(0.33, 0.21, 0.51, 1),
            on_release=lambda x: self.advance_phase()
        )

        layout.add_widget(self.status_label)
        layout.add_widget(scroll)
        layout.add_widget(self.action_btn)
        self.add_widget(layout)

    def on_enter(self, *args):
        self.update_ui()
        return super().on_enter(*args)

    def update_ui(self):
        app = MDApp.get_running_app()
        engine = app.game_engine

        if engine.game_over:
            self.manager.current = 'game_over'
            return

        # وضعیت راند و فاز
        phase_str = '☀️ روز' if engine.phase == 'day' else '🌙 شب'
        status = f"راند {engine.round_number} - {phase_str}"
        self.status_label.text = reshape_text(status)

        # دکمهٔ عملیات
        if engine.phase == 'day':
            self.action_btn.text = reshape_text("رفتن به رأی‌گیری روز")
        else:
            self.action_btn.text = reshape_text("شروع عملیات شب")

        # لیست بازیکنان زنده
        alive = engine.get_alive_players()
        if alive:
            lines = [reshape_text(f"• {p.name} ({get_role_display(p.role)})") for p in alive]
            self.players_list.text = '\n'.join(lines)
        else:
            self.players_list.text = reshape_text("کسی زنده نیست!")

    def advance_phase(self):
        app = MDApp.get_running_app()
        engine = app.game_engine
        if engine.game_over:
            return

        if engine.phase == 'day':
            self.manager.current = 'voting'
        else:
            self.manager.current = 'night'

    def show_message(self, msg):
        card = MDCard(
            size_hint=(0.8, None),
            height="50dp",
            pos_hint={'center_x': 0.5, 'y': 0.1},
            padding="10dp",
            radius=[10],
            elevation=3,
            md_bg_color=(0.15, 0.15, 0.15, 1)
        )
        label = MDLabel(
            text=reshape_text(msg),
            font_name='PersianFont',
            halign='center',
            theme_text_color="Custom",
            text_color=(1, 1, 1, 1)
        )
        card.add_widget(label)
        self.add_widget(card)
        Clock.schedule_once(lambda dt: self.remove_widget(card), 2)


class VotingScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.name = 'voting'
        self.votes = {}
        self.build_ui()

    def build_ui(self):
        layout = MDBoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
        self.title = MDLabel(text=reshape_text("رأی‌گیری روز"), halign="center", font_style="H6")
        self.candidates_grid = MDBoxLayout(orientation='vertical', spacing=dp(5), size_hint_y=None)
        self.candidates_grid.bind(minimum_height=self.candidates_grid.setter('height'))
        scroll = ScrollView()
        scroll.add_widget(self.candidates_grid)
        self.submit_btn = MDRaisedButton(
            text=reshape_text("ثبت رأی و پایان روز"),
            size_hint=(0.7, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            md_bg_color=(0.91, 0.27, 0.38, 1),
            on_release=self.submit_votes
        )
        layout.add_widget(self.title)
        layout.add_widget(scroll)
        layout.add_widget(self.submit_btn)
        self.add_widget(layout)

    def on_enter(self):
        self.votes = {}
        app = MDApp.get_running_app()
        players = app.game_engine.get_alive_players()
        self.candidates_grid.clear_widgets()
        for p in players:
            btn = MDRaisedButton(
                text=reshape_text(f"{p.name} (0 رأی)"),
                size_hint_y=None,
                height=dp(50),
                md_bg_color=(0.2, 0.2, 0.3, 1)
            )
            btn.player_id = p.id
            btn.bind(on_release=self.add_vote)
            self.candidates_grid.add_widget(btn)

    def add_vote(self, instance):
        pid = instance.player_id
        self.votes[pid] = self.votes.get(pid, 0) + 1
        for child in self.candidates_grid.children:
            if hasattr(child, 'player_id'):
                count = self.votes.get(child.player_id, 0)
                app = MDApp.get_running_app()
                name = [p.name for p in app.game_engine.get_alive_players() if p.id == child.player_id][0]
                child.text = reshape_text(f"{name} ({count} رأی)")

    def submit_votes(self, instance):
        app = MDApp.get_running_app()
        eliminated = app.game_engine.day_vote(self.votes)

        if eliminated is not None:
            name = [p.name for p in app.game_engine.players if p.id == eliminated][0]
            msg = f"{name} حذف شد!"
        else:
            msg = "آرا مساوی؛ کسی حذف نشد"

        card = MDCard(
            size_hint=(0.85, None),
            height="60dp",
            pos_hint={'center_x': 0.5, 'y': 0.05},
            padding="15dp",
            radius=[15],
            elevation=2,
            md_bg_color=(0.15, 0.15, 0.15, 1)
        )
        label = MDLabel(
            text=reshape_text(msg),
            font_name='PersianFont',
            font_size="16sp",
            halign='center',
            theme_text_color="Custom",
            text_color=(1, 1, 1, 1)
        )
        card.add_widget(label)
        self.add_widget(card)

        def go_next(dt):
            self.remove_widget(card)
            # بعد از رأی‌گیری، فاز به شب تغییر کرده؛ بازیکن را به صفحهٔ اصلی می‌فرستیم
            self.manager.current = 'game_play'

        Clock.schedule_once(go_next, 2)


class NightScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.name = 'night'
        self.mafia_target = None
        self.doctor_target = None
        self.detective_target = None
        self.build_ui()

    def build_ui(self):
        layout = MDBoxLayout(orientation='vertical', padding=dp(20), spacing=dp(15))

        layout.add_widget(MDLabel(
            text=reshape_text("فاز شب"), halign="center", font_style="H4"
        ))

        mafia_box = MDBoxLayout(orientation='vertical', spacing=dp(5), size_hint_y=None, height=dp(80))
        mafia_box.add_widget(MDLabel(
            text=reshape_text("هدف مافیا (کشته):"), halign="right", theme_text_color="Secondary"
        ))
        self.mafia_dropdown = self.create_dropdown("mafia")
        mafia_box.add_widget(self.mafia_dropdown)
        layout.add_widget(mafia_box)

        doctor_box = MDBoxLayout(orientation='vertical', spacing=dp(5), size_hint_y=None, height=dp(80))
        doctor_box.add_widget(MDLabel(
            text=reshape_text("هدف دکتر (نجات):"), halign="right", theme_text_color="Secondary"
        ))
        self.doctor_dropdown = self.create_dropdown("doctor")
        doctor_box.add_widget(self.doctor_dropdown)
        layout.add_widget(doctor_box)

        detective_box = MDBoxLayout(orientation='vertical', spacing=dp(5), size_hint_y=None, height=dp(80))
        detective_box.add_widget(MDLabel(
            text=reshape_text("هدف کارآگاه (استعلام):"), halign="right", theme_text_color="Secondary"
        ))
        self.detective_dropdown = self.create_dropdown("detective")
        detective_box.add_widget(self.detective_dropdown)
        layout.add_widget(detective_box)

        self.process_btn = MDRaisedButton(
            text=reshape_text("پایان شب"),
            size_hint=(0.5, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            md_bg_color=(0.33, 0.21, 0.51, 1),
            on_release=self.process_night
        )
        layout.add_widget(BoxLayout(size_hint_y=0.2))
        layout.add_widget(self.process_btn)
        self.add_widget(layout)

    def create_dropdown(self, dropdown_type):
        txt = MDTextField(
            hint_text=" ",
            mode="rectangle",
            readonly=True,
            size_hint_x=0.8,
            pos_hint={'center_x': 0.5},
            font_name='PersianFont',
            halign='right'
        )
        apply_persian_font(txt)
        txt.dropdown_type = dropdown_type
        menu = MDDropdownMenu(
            caller=txt,
            items=[],
            width_mult=4
        )
        txt.bind(focus=lambda instance, value: self.open_dropdown(instance, menu) if value else None)
        return txt

    def open_dropdown(self, instance, menu):
        app = MDApp.get_running_app()
        players = app.game_engine.get_alive_players()
        menu.items = [
            {
                "text": reshape_text(p.name),
                "viewclass": "OneLineListItem",
                "on_release": lambda x=p: self.select_player(instance, x, menu),
                "font_name": "PersianFont"
            } for p in players
        ]
        menu.open()

    def select_player(self, instance, player, menu):
        instance.text = reshape_text(player.name)
        if instance.dropdown_type == 'mafia':
            self.mafia_target = player.id
        elif instance.dropdown_type == 'doctor':
            self.doctor_target = player.id
        elif instance.dropdown_type == 'detective':
            self.detective_target = player.id
        menu.dismiss()

    def process_night(self, instance):
        app = MDApp.get_running_app()
        if app.game_engine.phase != "night":
            return

        # اجرای فاز شب و دریافت نتیجهٔ استعلام کارآگاه
        detective_result = app.game_engine.night_phase(
            self.mafia_target,
            self.doctor_target,
            self.detective_target
        )

        if app.game_engine.game_over:
            self.manager.current = 'game_over'
        else:
            # نمایش نتیجهٔ استعلام کارآگاه در یک دیالوگ
            self.show_detective_result(detective_result)

    def show_detective_result(self, result):
        """نمایش نتیجهٔ استعلام کارآگاه"""
        if self.detective_target is None:
            # اگر کارآگاه کسی را انتخاب نکرده بود
            msg = "کارآگاه کسی را انتخاب نکرد."
        else:
            target_name = [p.name for p in MDApp.get_running_app().game_engine.players
                          if p.id == self.detective_target][0]
            if result is True:
                msg = f"کارآگاه تشخیص داد که {target_name} مافیا است."
            elif result is False:
                msg = f"کارآگاه تشخیص داد که {target_name} مافیا نیست."
            else:
                msg = f"کارآگاه {target_name} را بررسی کرد."

        self.result_dialog = MDDialog(
            title=reshape_text("نتیجهٔ استعلام کارآگاه"),
            text=reshape_text(msg),
            buttons=[
                MDRaisedButton(
                    text=reshape_text("ادامه"),
                    on_release=lambda x: self.go_to_game_play()
                ),
            ],
        )
        self.result_dialog.open()

    def go_to_game_play(self):
        """بستن دیالوگ و رفتن به صفحهٔ اصلی بازی"""
        self.result_dialog.dismiss()
        self.manager.current = 'game_play'



class GameOverScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.name = 'game_over'
        layout = MDBoxLayout(orientation='vertical', padding=dp(40), spacing=dp(20))
        self.result_label = MDLabel(halign="center", font_style="H3")
        btn = MDRaisedButton(
            text=reshape_text("بازی جدید"),
            size_hint=(0.5, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            on_release=lambda x: setattr(self.manager, 'current', 'welcome')
        )
        layout.add_widget(self.result_label)
        layout.add_widget(btn)
        self.add_widget(layout)

    def on_enter(self):
        app = MDApp.get_running_app()
        self.result_label.text = reshape_text(f"🏆 برنده: {app.game_engine.winner} 🏆")


# ----------------------------------------------------------------------
# اپ اصلی
# ----------------------------------------------------------------------
class MafiaApp(MDApp):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.night_result = None
        self.game_engine = None

    def build(self):
        self.theme_cls.theme_style = "Dark"

        # تنظیم فونت‌ها برای کل برنامه
        self.theme_cls.font_styles["H1"] = ["PersianFont", 96, False, None]
        self.theme_cls.font_styles["H2"] = ["PersianFont", 60, False, None]
        self.theme_cls.font_styles["H3"] = ["PersianFont", 48, False, None]
        self.theme_cls.font_styles["H4"] = ["PersianFont", 34, False, None]
        self.theme_cls.font_styles["H5"] = ["PersianFont", 24, False, None]
        self.theme_cls.font_styles["H6"] = ["PersianFont", 20, False, None]
        self.theme_cls.font_styles["Subtitle1"] = ["PersianFont", 16, False, None]
        self.theme_cls.font_styles["Subtitle2"] = ["PersianFont", 14, False, None]
        self.theme_cls.font_styles["Body1"] = ["PersianFont", 16, False, None]
        self.theme_cls.font_styles["Body2"] = ["PersianFont", 14, False, None]
        self.theme_cls.font_styles["Button"] = ["PersianFont", 14, False, None]
        self.theme_cls.font_styles["Caption"] = ["PersianFont", 12, False, None]
        self.theme_cls.font_styles["Overline"] = ["PersianFont", 10, False, None]

        self.night_result = None
        self.game_engine = None

        # تعیین فونت پیش‌فرض لیبل‌های معمولی
        from kivy.uix.label import Label
        Label.default_font_name = 'PersianFont'

        sm = ScreenManager()
        sm.add_widget(WelcomeScreen())
        sm.add_widget(RoleRevealScreen())
        sm.add_widget(NamePlayersScreen())
        sm.add_widget(GamePlayScreen())
        sm.add_widget(VotingScreen())
        sm.add_widget(NightScreen())
        sm.add_widget(GameOverScreen())

        return sm


# ثبت فونت فارسی (فایل فونت باید موجود باشد)
LabelBase.register(name='PersianFont', fn_regular=resource_path('fonts/Vazirmatn-Regular.ttf'))

if __name__ == "__main__":
    MafiaApp().run()
