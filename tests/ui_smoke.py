"""Offscreen UI smoke test for the rebuilt editor shell and task runner.

Run from the project root:

    python tests/ui_smoke.py
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from mzb.engine import crosshair as ch_engine
from mzb.engine import performance_monitor as pm
from mzb.engine import screen_recorder as sr_engine
from mzb.engine import system_tweaks
from mzb.engine.state import AppState
from mzb.ui.fonts import load_fonts
from mzb.ui.fps_overlay import PaintedMonitor
from mzb.ui.main_window import NAV, MainWindow
from mzb.ui.theme import build_stylesheet
from mzb.ui.widgets import NavButton


def main() -> int:
    app = QApplication([])
    load_fonts()
    app.setStyleSheet(build_stylesheet("amber"))
    state = AppState()
    state.set("auto_connect", False)
    state.set("adb_boost_selected", [])
    win = MainWindow(state)
    win.resize(1330, 880)
    win.show()
    app.processEvents()

    assert win.stack.currentWidget() is win.pages["dashboard"]
    win._create_page("clean")
    win.pages["clean"].auto_scan = False

    for name in (
        "dashboard", "editor", "joystick", "resolution",
        "display_resolution", "gameloop_settings", "mouse_dpi",
        "display_studio", "crosshair", "recorder", "jump_prone", "macro",
        "ram_cleaner", "optimize",
        "safe_tweaks", "adb_boost", "launcher", "clean", "backups", "settings", "editor",
    ):
        win._select(name)
        app.processEvents()
        assert win.stack.currentWidget() is win.pages[name]
    assert win.pages["launcher"].title == "GameLoop / PUBG Mobile Launcher"
    assert win.pages["joystick"].title == "Joystick Speed Editor"
    assert win.pages["clean"].title == "Deep Clean"
    assert win.pages["resolution"].title == "GameLoop Resolution"
    assert win.pages["display_resolution"].title == "Display Resolution"
    assert win.pages["gameloop_settings"].title == "GameLoop Settings"
    assert win.pages["mouse_dpi"].title == "Mouse Studio"
    assert win.pages["display_studio"].title == "FPS Overlay & Visuals"
    assert win.pages["crosshair"].title == "Crosshair"
    assert win.pages["recorder"].title == "Screen Recorder"
    assert win.pages["optimize"].title == "Performance & Boost"
    assert win.pages["safe_tweaks"].title == "Safe Tweaks"
    assert win.pages["macro"].title == "Macro / Recoil"
    assert win.pages["ram_cleaner"].title == "RAM Cleaner"
    assert win.pages["adb_boost"].title == "ADB Boost"

    # Every registered page has a sidebar button, and all buttons fit.
    nav_buttons = sorted(
        win.sidebar.findChildren(NavButton), key=lambda button: button.y()
    )
    assert len(nav_buttons) == len(NAV) == 20
    for upper, lower in zip(nav_buttons, nav_buttons[1:]):
        assert lower.y() >= upper.y() + upper.height()
    assert nav_buttons[-1].y() + nav_buttons[-1].height() <= win.nav_list.height()

    # Window controls live in the toolbar; the rail keeps none.
    button_type = type(win.min_btn)
    for button in (win.min_btn, win.max_btn, win.close_btn):
        assert button.objectName() == "windowBtn"
        assert button.parent() is win.topbar
    assert not win.sidebar.findChildren(button_type, "windowBtn")
    assert win.min_btn.toolTip() == "Minimize"
    assert win.close_btn.toolTip() == "Hide to notification area (tray)"
    assert win.max_btn.kind() == "max"
    win.max_btn.click()
    app.processEvents()
    assert win.isMaximized()
    assert win.max_btn.kind() == "restore"
    win.max_btn.click()
    app.processEvents()
    assert not win.isMaximized()
    assert win.max_btn.kind() == "max"
    win.min_btn.click()
    app.processEvents()
    assert win.isMinimized()
    win.showNormal()
    app.processEvents()
    assert not win.isMinimized()

    dashboard = win.pages["dashboard"]
    assert dashboard.anti_btn.text().endswith("Off")
    dashboard.anti_btn.click()
    assert dashboard.anti_btn.text().endswith("On")
    dashboard.anti_btn.click()
    assert dashboard.anti_btn.text().endswith("Off")
    assert dashboard.kill_btn.text() == "Kill GameLoop"

    resolution = win.pages["resolution"]
    assert resolution.grid.count() >= 9
    assert len(resolution._monitors) >= 1
    if resolution._current is not None:
        if not resolution._name_for(resolution._current):
            assert resolution.add_current_btn.isEnabled()
            assert resolution.add_current_btn.text() == "Add this resolution"

    display_page = win.pages["display_resolution"]
    assert display_page.res_combo.count() >= 1
    if display_page._game_res is not None:
        wanted = (display_page._game_res.width, display_page._game_res.height)
        assert any(
            display_page.res_combo.itemData(index) == wanted
            for index in range(display_page.res_combo.count())
        )

    gls_page = win.pages["gameloop_settings"]
    assert gls_page.render_mode.count() >= 3
    assert gls_page.memory.count() >= 7
    assert gls_page.cpu.count() >= 5
    assert gls_page.vm_dpi.count() >= 6
    assert gls_page.game_definition.count() >= 3
    assert gls_page.game_quality.count() >= 4
    assert gls_page.game_fps.count() >= 5
    assert gls_page.model_preset.count() >= 2
    assert gls_page.apply_btn.text() == "Apply GameLoop settings"
    gls_page.dpi_aware.setChecked(not gls_page.dpi_aware.isChecked())
    assert gls_page.state_pill.text() == "Unsaved changes"
    gls_page._refresh()

    mouse_page = win.pages["mouse_dpi"]
    assert mouse_page.pointer_slider.minimum() == 1
    assert mouse_page.pointer_slider.maximum() == 20
    assert mouse_page.speed_preset.count() >= 5
    assert mouse_page.double_click_preset.count() >= 4
    assert mouse_page.wheel_preset.count() >= 4
    assert mouse_page.profile_combo.count() >= 1
    assert len(mouse_page.stage_dpi) == 5
    assert len(mouse_page.stage_speed) == 5
    assert mouse_page.polling_rate.count() >= 5
    assert len(mouse_page.button_combos) == 5
    assert mouse_page.apply_btn.text() == "Apply mouse settings"
    mouse_page.speed_preset.setCurrentIndex(3)
    assert mouse_page.state_pill.text() == "Unsaved changes"
    assert mouse_page.pointer_value.text().endswith("/ 20")
    mouse_page.hardware_dpi.setValue(800)
    mouse_page.game_sensitivity.setValue(1.25)
    assert mouse_page.edpi_value.text() == "eDPI: 1000"
    mouse_page._refresh()

    studio_page = win.pages["display_studio"]
    assert studio_page.layout_combo.count() == 8
    assert len(studio_page._sensor_checks) == 27
    assert studio_page.preset_combo.count() == 10
    assert studio_page.channel_combo.count() == 4
    assert studio_page.tint_slider.maximum() == 40
    assert studio_page.dark_slider.maximum() == 100
    assert studio_page._overlay is None
    assert not studio_page.visual_config.filter_enabled
    assert studio_page.monitor_toggle_btn.text() == "Show monitor"
    assert studio_page.visual_toggle_btn.text().startswith("Toggle visual")
    studio_page._refresh_preview()
    assert studio_page._preview_values["fps"].text() != ""
    studio_page._reset_fps()

    assert len(studio_page.style_tiles) == len(pm.STYLES) == 10
    assert studio_page.position_combo.count() == len(pm.POSITIONS)
    assert studio_page.scale_slider.maximum() == 250
    assert studio_page.bench_combo.count() == len(pm.BENCHMARK_SECONDS)
    assert studio_page.bench_btn.text() == "Run benchmark"
    studio_page._paint_style_tiles()
    assert not studio_page.style_tiles[0].image.pixmap().isNull()
    for style in pm.STYLES:
        if style == "tiles":
            continue
        demo = PaintedMonitor(pm.MonitorConfig(style=style, scale=150), demo=True)
        demo._resize()
        assert not demo.grab().isNull(), style
        demo.deleteLater()

    jump_page = win.pages["jump_prone"]
    assert jump_page.title == "Jump & Prone"
    assert len(jump_page.cards) >= 1
    card = jump_page.cards[0]
    assert card.trigger_combo.count() == 5
    assert card.trigger_combo.itemData(0) == "middle"
    assert card.mode_combo.count() == 3
    assert card.when_combo.count() == 4
    assert card.hold_spin.maximum() == 500
    assert card.keys_edit.maxLength() == 40
    assert jump_page.arm_btn.text() == "Arm combos"
    assert not jump_page.timer.isActive()
    assert not jump_page.runtime.running
    before = len(jump_page.cards)
    jump_page.add_binding()
    assert len(jump_page.cards) == before + 1
    jump_page.remove_binding(jump_page.cards[-1])
    app.processEvents()
    assert len(jump_page.cards) == before

    cross_page = win.pages["crosshair"]
    assert cross_page.shape_combo.count() == len(ch_engine.SHAPES)
    assert len(cross_page.tiles) == len(ch_engine.PRESETS)
    assert len(cross_page.swatches) == len(ch_engine.COLORS)
    assert cross_page.toggle_btn.text() in ("Show crosshair", "Hide crosshair")
    cross_page.size_slider.setValue(cross_page.size_slider.value())

    rec_page = win.pages["recorder"]
    assert rec_page.fps_combo.count() == len(sr_engine.FPS_CHOICES)
    assert rec_page.res_combo.count() == len(sr_engine.RESOLUTIONS)
    assert rec_page.quality_combo.count() == len(sr_engine.QUALITIES)
    assert rec_page.replay_combo.count() == len(sr_engine.REPLAY_CHOICES)
    assert rec_page.limit_combo.count() == len(sr_engine.LIMIT_CHOICES)
    assert rec_page.monitor_combo.count() >= 1
    assert len(rec_page.hotkey_fields) == 4
    assert rec_page.record_btn.text() == "Start recording"
    assert not rec_page.recorder.recording

    macro_page = win.pages["macro"]
    assert macro_page.macro_mode.count() == 4
    assert macro_page.action_kind.count() >= 10
    assert macro_page.macro_list.count() >= 1
    assert len(macro_page.umt_values) == 4
    assert macro_page.umt_delay.value() >= 1
    assert macro_page.arm_btn.text() == "Arm macros"
    assert not macro_page.timer.isActive()
    assert not macro_page.overlay.isVisible()

    ram_page = win.pages["ram_cleaner"]
    assert ram_page.clean_btn.text() == "Free up RAM"
    assert ram_page.deep_btn.text() == "Deep clean (admin)"
    assert ram_page.protect_game.isChecked()
    assert ram_page.proc_log.isReadOnly()

    optimize = win.pages["optimize"]
    assert len(optimize.cards) == 8
    assert "System Restore" in optimize.restore_check.text()
    assert optimize.apply_btn.text() == "Apply selected"
    assert optimize.revert_btn.text() == "Revert selected"
    # Windows tools moved off this page.
    for gone in ("system_cards", "win_tabs", "power_combo", "startup_list"):
        assert not hasattr(optimize, gone), gone
    optimize.safe_tweaks_btn.click()
    app.processEvents()
    assert win.stack.currentWidget() is win.pages["safe_tweaks"]

    safe = win.pages["safe_tweaks"]
    assert len(safe.cards) == len(system_tweaks.TWEAKS) >= 28
    assert safe.apply_btn.text() == "Apply selected tweaks"
    assert safe.plan_btn.text() in ("Create & activate", "Update & re-apply")
    assert safe.startup_list.count() >= 1
    # Category filter shows only that category; "All" shows everything.
    safe._set_category("Privacy")
    shown = safe._shown_cards()
    assert shown and all(card.tweak.category == "Privacy" for card in shown)
    safe._set_category("All")
    assert len(safe._shown_cards()) == len(system_tweaks.TWEAKS)
    safe._select_recommended()
    assert set(safe._selected_ids()) == set(system_tweaks.RECOMMENDED)
    safe._clear()
    assert safe._selected_ids() == []
    # The power-plan status arrives from a background read.
    deadline = QTimer()
    loop = QEventLoop()
    deadline.singleShot(15000, loop.quit)
    poll = QTimer()
    poll.timeout.connect(lambda: (not safe._plan_reading) and loop.quit())
    poll.start(50)
    loop.exec()
    poll.stop()
    assert not safe._plan_reading
    assert safe.plan_pill.text() in ("Active", "Not active", "Not created")
    assert safe.power_combo.count() >= 1

    boost_page = win.pages["adb_boost"]
    assert len(boost_page.cards) == 13
    assert boost_page.launch_btn.text() == "Launch optimized engine"
    assert boost_page._selected_ids() == []

    cleaner = win.pages["clean"]
    assert len(cleaner._targets) == len(cleaner._rows)
    assert not cleaner.clean_btn.isEnabled()
    assert not cleaner.clean_folder_btn.isEnabled()

    joystick = win.pages["joystick"]
    assert len(joystick.cards) == 4
    if joystick._entries:
        changed = 151 if joystick._current_speeds[0] != 151 else 152
        joystick._set_all(changed)
        assert joystick.apply_btn.isEnabled()
        for card, value in zip(joystick.cards, joystick._current_speeds):
            card.set_value(value)
        assert not joystick.apply_btn.isEnabled()

    # Task runner success path.
    loop = QEventLoop()
    steps, results = [], []

    def success(step):
        step("doing work")
        return 42

    def done(status, result):
        results.append((status, result))
        loop.quit()

    worker = win.start_task(success, steps.append, done)
    assert worker is not None
    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    assert steps == ["doing work"], steps
    assert results == [("ok", 42)], results
    assert win.task is None
    assert not win.is_busy

    # Task runner exception path.
    loop = QEventLoop()
    results.clear()

    def failure(_step):
        raise RuntimeError("boom")

    def done_error(status, result):
        results.append((status, result))
        loop.quit()

    win.start_task(failure, lambda _text: None, done_error)
    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    assert results and results[0][0] == "error", results
    assert isinstance(results[0][1], RuntimeError)
    assert not win.is_busy

    # Both sections render their complete card sets and are independent.
    editor = win.pages["editor"]
    assert len(editor.lobby.groups) == 3
    assert len(editor.battle.groups) == 3
    editor.lobby.groups["style"].button(2).setChecked(True)
    editor.lobby._apply_preset(6, 8)
    assert editor.lobby.selected() == {"quality": 6, "fps": 8, "style": 2}
    assert editor.battle.selected() is None

    # The shell renders at the target size.
    win._select("editor")
    app.processEvents()
    pixmap = win.grab()
    assert not pixmap.isNull() and pixmap.width() == win.width()

    # The close button is wired to the real window close path.
    win.close_btn.click()
    app.processEvents()
    assert not win.isVisible()
    print("UI_SMOKE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
