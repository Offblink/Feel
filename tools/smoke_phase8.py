"""Phase 8 冒烟：悬停帧预览、主题渐变过渡、空态/错误态。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# 冒烟会改 cfg（播放模式/OCR/排序）与 sqlite：隔离到 scratch，绝不写用户 %APPDATA%/Feel
import os  # noqa: E402
os.environ['APPDATA'] = 'C:/tmp/scratch/feel-phase8/appdata'

from PySide6.QtCore import QPoint, QEvent, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from feel.app import FeelWindow  # noqa: E402
from feel.ui.widgets.frame_preview import TIME_BAR_H  # noqa: E402
from feel.config import cfg  # noqa: E402
from feel.ui.widgets.theme_transition import ThemeTransitionOverlay  # noqa: E402
from tools.gen_test_media import main as gen_media  # noqa: E402
from qfluentwidgets import Theme, isDarkTheme  # noqa: E402

OUT = Path('C:/tmp/scratch/feel-phase8')
MEDIA = OUT / 'media'


def wait_for(predicate, timeout=6000, interval=50):
    elapsed = 0
    while elapsed < timeout:
        if predicate():
            return True
        QTest.qWait(interval)
        elapsed += interval
    return False


def main() -> int:
    import shutil
    if MEDIA.exists():
        shutil.rmtree(MEDIA)
    gen_media(MEDIA)

    app = QApplication(sys.argv)
    window = FeelWindow()
    window.resize(1180, 780)
    window.show()
    window.setMicaEffectEnabled(False)
    QTest.qWait(400)

    page = window.playerPage

    # ---- 视频悬停帧预览 ----
    window.open_path(MEDIA / 'video.mp4')
    assert wait_for(lambda: page.engine.duration > 0, 5000)
    slider = page.seekBar.slider
    slider.resize(600, 28)
    QTest.qWait(200)
    hover_pos = slider.mapToGlobal(QPoint(300, 14))
    slider.hovered.emit(1000, hover_pos)
    assert wait_for(lambda: page.preview.isVisible(), 3000), '预览未显示'
    assert page.preview._image is not None, '视频预览无帧'
    assert page.preview._time_ms == 1000, page.preview._time_ms
    # 底部时间条要真的画出「几分几秒」：取底部 24px 里的亮像素（文字）计数
    grab = page.preview.grab().toImage()
    bar_top = grab.height() - TIME_BAR_H
    bright = 0
    for yy in range(bar_top, grab.height()):
        for xx in range(grab.width()):
            color = grab.pixelColor(xx, yy)
            if color.red() > 150 and color.green() > 150 and color.blue() > 150:
                bright += 1
    assert bright > 20, f'预览底部没有画出时间文本：亮像素 {bright}'
    slider.hoverLeft.emit()
    QTest.qWait(100)
    assert not page.preview.isVisible(), '离开后预览未隐藏'
    print('video hover frame preview OK')

    # ---- 音频悬停：不弹浮层（避免与进度点抢位置） ----
    window.open_path(MEDIA / 'audio.wav')
    assert wait_for(lambda: page.engine.duration > 0, 5000)
    slider.hovered.emit(800, hover_pos)
    QTest.qWait(150)
    assert not page.preview.isVisible(), '音频不该弹帧预览'
    slider.hoverLeft.emit()
    print('audio hover has no popup OK')

    # 进度条只有一个点：悬停不放大手柄（旧版会留白色光圈）
    slider.handle.enterEvent(None)
    assert slider.handle.radius == 5, slider.handle.radius
    slider.handle.leaveEvent(None)
    assert slider.handle.radius == 5, slider.handle.radius
    print('seek handle has no hover halo OK')

    # ---- 主题渐变过渡 ----
    before = cfg.themeMode.value
    assert window.registry.trigger('toggle_theme')
    overlay = window.findChild(ThemeTransitionOverlay)
    assert overlay is not None, '缺少过渡层'
    QTest.qWait(600)
    assert isDarkTheme() == (before != Theme.DARK)
    assert window.findChild(ThemeTransitionOverlay) is None, '过渡层未销毁'
    print('theme gradient transition OK', before, '->', cfg.themeMode.value)

    # 收藏心形把颜色烘进 pixmap（不是 FluentIcon，库不会跟着主题重染）：
    # 切主题后必须重画，否则深→浅时白色描边留在白底上（用户报「看不见」）。
    def heart_rgb() -> tuple:
        img = page.favoriteBtn.grab().toImage()
        best = None
        for yy in range(img.height()):
            for xx in range(img.width()):
                color = img.pixelColor(xx, yy)
                if color.alpha() >= 200 and (best is None or color.alpha() > best.alpha()):
                    best = color
        return (best.red(), best.green(), best.blue())

    window.store.set_favorite(page.current_path, False)   # 归一：未收藏 = 描边心
    page._refresh_favorite()
    window.registry.trigger('toggle_theme')
    QTest.qWait(600)
    heart = heart_rgb()
    if isDarkTheme():
        assert min(heart) > 200, f'深色主题下收藏描边应是白色，实得 {heart}'
    else:
        assert max(heart) < 120, f'浅色主题下收藏描边应是墨色，实得 {heart}'
    print('favorite heart follows theme OK', heart)

    # 设置页主题控件：图标按钮（不是 Off/On 开关），图标随主题翻转
    window.switchTo(window.settingsPage)
    QTest.qWait(300)
    card = window.settingsPage.themeCard
    from qfluentwidgets import SwitchButton  # noqa: E402
    assert card.findChild(SwitchButton) is None, '主题不该再用 Off/On 开关'
    button = card.themeButton
    assert button.isVisible(), '主题按钮不可见'
    page.engine.pause()  # 音频播放中做全局 QSS 刷新会偶发冻屏（已知限制）
    before_dark = isDarkTheme()
    before_icon = button.icon().cacheKey()
    button.click()
    QTest.qWait(700)
    assert isDarkTheme() != before_dark, '点击主题按钮没有换肤'
    assert button.icon().cacheKey() != before_icon, '主题按钮图标没跟着主题变'
    assert window.findChild(ThemeTransitionOverlay) is None, '过渡层未销毁'
    print('settings theme button OK', before_dark, '->', isDarkTheme())
    # 复位浅色
    if isDarkTheme():
        window.registry.trigger('toggle_theme')
        QTest.qWait(500)

    # ---- 空态：导航进没有媒体的目录（D9：资料库目录只由显式导航改变，
    # 播放队列的 set_entries 只做同目录同步，不再负责清空卡片墙）----
    empty_dir = OUT / 'emptydir'
    empty_dir.mkdir(exist_ok=True)
    (empty_dir / 'note.txt').write_text('no media here')
    window.switchTo(window.shelfPage)
    window.shelfPage.navigate_to(empty_dir)
    QTest.qWait(150)
    assert not window.shelfPage.cards
    assert window.shelfPage.emptyLabel.isVisible()
    viewport = window.shelfPage.scroll.viewport()
    assert window.shelfPage.emptyLabel.geometry().width() == viewport.width(), (
        window.shelfPage.emptyLabel.geometry(), viewport
    )
    assert window.shelfPage.emptyLabel.alignment() & Qt.AlignHCenter
    print('empty shelf state OK')

    # ---- 错误态：打开没有媒体的目录 ----
    empty_dir = OUT / 'emptydir'
    empty_dir.mkdir(exist_ok=True)
    (empty_dir / 'note.txt').write_text('no media here')
    entries_before = len(window.playerPage.entries)
    window.open_path(empty_dir / 'note.txt')
    QTest.qWait(300)
    assert len(window.playerPage.entries) == entries_before, '不应改变现有队列'
    from qfluentwidgets import InfoBar
    assert window.findChildren(InfoBar), '缺少错误提示'
    print('error state (no media) OK')

    window.grab().save(str(OUT / 'window_phase8.png'))
    print('SMOKE PHASE8 OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
