"""像素级复刻 Yunzai 版卡片的公共 CSS。

``@import`` 依赖的 fonts.loli.net 在本机不可达，因此把 Oswald / JetBrains Mono
以 data URI 内嵌；中文回退到系统自带的 Noto Sans CJK SC。
"""

from __future__ import annotations

import base64
from pathlib import Path

from ..xiaoan_paths import FONT_PATH

_FALLBACK_CJK = "'Noto Sans SC', 'Noto Sans CJK SC', 'MiSans', 'Noto Color Emoji', sans-serif"
_MONO = "'JetBrains Mono', 'Noto Sans CJK SC', monospace"
_OSWALD = "'Oswald', 'Noto Sans CJK SC', sans-serif"


def _font_face(family: str, path: Path, weight: int) -> str:
    try:
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return ""
    return (
        "@font-face{font-family:'%s';font-style:normal;font-weight:%d;font-display:swap;"
        "src:url(data:font/woff2;base64,%s) format('woff2');}"
    ) % (family, weight, encoded)


_FONT_FACES = "".join(
    [
        _font_face("Oswald", FONT_PATH / "Oswald.woff2", 500),
        _font_face("Oswald", FONT_PATH / "Oswald.woff2", 700),
        _font_face("JetBrains Mono", FONT_PATH / "JetBrainsMono.woff2", 500),
        _font_face("JetBrains Mono", FONT_PATH / "JetBrainsMono.woff2", 700),
        _font_face("JetBrains Mono", FONT_PATH / "JetBrainsMono.woff2", 800),
    ]
)

COMMON_CSS = (
    _FONT_FACES
    + """
    :root {
      /* iOS 高级冷色调渐变体系 */
      --ios-blue: #007AFF;
      --ios-indigo: #5856D6;
      --ios-teal: #5AC8FA;
      --accent-gradient: linear-gradient(135deg, var(--ios-blue) 0%, var(--ios-indigo) 100%);
      --accent-color: var(--ios-blue);

      /* 升级版光学毛玻璃材质 */
      --glass-bg: rgba(255, 255, 255, 0.65);
      --glass-border: rgba(255, 255, 255, 0.8);
      --glass-shadow: 0 12px 40px rgba(0, 0, 0, 0.08);

      --text-dark: #1d1d1f;
      --text-light: #86868b;
    }

    * { margin: 0; padding: 0; box-sizing: border-box; }

    /* 核心修复：彻底解决网页端/Puppeteer截图底部留白问题 */
    html, body {
      height: max-content;
      min-height: 0;
    }

    body {
      /* 液态空间感背景：冷色系多重径向渐变融合 */
      background: radial-gradient(circle at 15% 50%, #e0c3fc, rgba(255,255,255,0) 60%),
                  radial-gradient(circle at 85% 30%, #8ec5fc, rgba(255,255,255,0) 60%),
                  radial-gradient(circle at 50% 80%, #c2e9fb, rgba(255,255,255,0) 60%),
                  #f5f7fa;
      color: var(--text-dark);
      font-family: -apple-system, BlinkMacSystemFont, __CJK__;
      padding: 32px;
      width: 700px;
      margin: 0 auto;
      overflow: hidden;
    }

    /* 文本描边阴影效果类 */
    .text-stroke {
      text-shadow: 0px 4px 12px rgba(0, 0, 0, 0.08);
      -webkit-text-stroke: 0.5px rgba(255, 255, 255, 0.8);
    }

    .cute-card {
      background: var(--glass-bg);
      backdrop-filter: blur(28px) saturate(180%);
      -webkit-backdrop-filter: blur(28px) saturate(180%);
      border: 1px solid var(--glass-border);
      border-radius: 36px; /* iOS 大圆角 */
      /* 强化边缘的高光内发光，体现物理厚度 */
      box-shadow: var(--glass-shadow), inset 0 1px 1px rgba(255, 255, 255, 0.9), inset 0 -1px 1px rgba(255, 255, 255, 0.3);
      padding: 32px;
      margin-bottom: 24px;
      position: relative;
      overflow: hidden;
    }

    /* 液态遮罩顶部反光 */
    .cute-card::before {
      content: '';
      position: absolute;
      top: 0; left: 0; right: 0; height: 120px;
      background: linear-gradient(180deg, rgba(255,255,255,0.5) 0%, rgba(255,255,255,0) 100%);
      pointer-events: none;
      border-radius: 36px 36px 0 0;
    }

    .header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 22px; position: relative; z-index: 2; }

    .title {
      font-size: 28px; font-weight: 800; letter-spacing: -0.5px;
      background: var(--accent-gradient);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      filter: drop-shadow(0px 4px 8px rgba(0, 122, 255, 0.2));
    }
    .title span { font-size: 36px; margin-right: 12px; }

    .status-badge {
      display: flex; align-items: center;
      background: rgba(255, 255, 255, 0.6);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(255, 255, 255, 0.8);
      color: #1a7a4a;
      padding: 8px 20px; border-radius: 30px; font-size: 15px; font-weight: 800;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.04);
    }
    .status-dot { width: 10px; height: 10px; background: #34C759; border-radius: 50%; margin-right: 10px; box-shadow: 0 0 10px rgba(52, 199, 89, 0.6); }

    .stats-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; position: relative; z-index: 2; }
    .stat-item {
      text-align: center; padding: 22px 12px;
      background: rgba(255, 255, 255, 0.45);
      backdrop-filter: blur(16px);
      border-radius: 26px;
      border: 1px solid rgba(255, 255, 255, 0.7);
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.04), inset 0 1px 0 rgba(255,255,255,0.8);
    }
    .stat-val { font-size: 28px; font-weight: 800; color: var(--ios-indigo); font-family: __OSWALD__; letter-spacing: -0.5px; }
    .stat-lbl { font-size: 12px; color: var(--text-light); margin-top: 6px; font-weight: 700; letter-spacing: 0.2px; }

    /* ── 群聊 Banner ── */
    .group-banner {
      display: flex; align-items: center; gap: 18px;
      background: rgba(255, 255, 255, 0.5);
      backdrop-filter: blur(16px);
      border: 1px solid rgba(255, 255, 255, 0.8);
      border-radius: 26px;
      padding: 16px 20px;
      margin-bottom: 20px;
      position: relative; z-index: 2;
      box-shadow: 0 4px 16px rgba(0,0,0,0.03);
    }
    .group-avatar {
      width: 60px; height: 60px; border-radius: 18px;
      object-fit: cover; flex-shrink: 0;
      border: 2px solid rgba(255,255,255,0.9);
      box-shadow: 0 4px 14px rgba(0,0,0,0.10);
    }
    .group-meta { flex: 1; min-width: 0; }
    .group-name {
      font-size: 18px; font-weight: 800; color: var(--text-dark);
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      letter-spacing: -0.3px;
    }
    .group-id {
      font-size: 12px; color: var(--text-light); font-weight: 700;
      margin-top: 4px; font-family: __MONO__; letter-spacing: 0.5px;
    }

    /* ── 进度条通用 ── */
    .pb-wrap { margin-top: 20px; position: relative; z-index: 2; }
    .pb-block {
      background: rgba(255,255,255,0.5);
      backdrop-filter: blur(14px);
      border: 1px solid rgba(255,255,255,0.8);
      border-radius: 24px;
      padding: 18px 20px;
      box-shadow: 0 4px 16px rgba(0,0,0,0.025);
      margin-bottom: 12px;
    }
    .pb-header {
      display: flex; justify-content: space-between; align-items: baseline;
      margin-bottom: 10px;
    }
    .pb-label { font-size: 13px; font-weight: 700; color: var(--text-light); letter-spacing: 0.2px; }
    .pb-value { font-size: 14px; font-weight: 800; color: var(--text-dark); font-family: __MONO__; }
    .pb-sub   { font-size: 11px; color: var(--text-light); font-weight: 600; margin-top: 6px; }
    .pb-track {
      width: 100%; height: 10px;
      background: rgba(0,0,0,0.05);
      border-radius: 10px; overflow: hidden;
      border: 1px solid rgba(255,255,255,0.5);
      box-shadow: inset 0 1px 4px rgba(0,0,0,0.04);
    }
    .pb-fill {
      height: 100%; border-radius: 10px;
      position: relative; transition: width 0.4s ease;
    }
    .pb-fill::after {
      content: ''; position: absolute; inset: 0;
      background: linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.28) 50%, transparent 100%);
    }
    /* 颜色主题 */
    .pb-fill.blue   { background: linear-gradient(90deg, #007AFF, #5856D6); box-shadow: 0 2px 8px rgba(0,122,255,0.35); }
    .pb-fill.green  { background: linear-gradient(90deg, #34C759, #30D158); box-shadow: 0 2px 8px rgba(52,199,89,0.35); }
    .pb-fill.orange { background: linear-gradient(90deg, #FF9500, #FF6B00); box-shadow: 0 2px 8px rgba(255,149,0,0.4); }
    .pb-fill.red    { background: linear-gradient(90deg, #FF3B30, #C0392B); box-shadow: 0 2px 8px rgba(255,59,48,0.4); }
    .pb-fill.teal   { background: linear-gradient(90deg, #5AC8FA, #32ADE6); box-shadow: 0 2px 8px rgba(90,200,250,0.35); }

    /* ── 行文字信息 ── */
    .info-row {
      display: flex; justify-content: space-between; align-items: center;
      padding: 13px 20px;
      background: rgba(255,255,255,0.48);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(255,255,255,0.8);
      border-radius: 20px;
      box-shadow: 0 3px 10px rgba(0,0,0,0.025);
      margin-bottom: 10px;
    }
    .info-lbl { font-size: 13px; font-weight: 700; color: var(--text-light); letter-spacing: 0.2px; }
    .info-val { font-size: 14px; font-weight: 800; color: var(--text-dark); font-family: __MONO__; text-align: right; }

    .section-title {
      font-size: 13px; font-weight: 800; color: var(--text-light);
      letter-spacing: 1px; text-transform: uppercase;
      margin-bottom: 12px; padding-left: 2px;
      position: relative; z-index: 2;
    }
    .section-title::before { content: none; }

    .log-list { display: flex; flex-direction: column; gap: 12px; position: relative; z-index: 2; }
    .log-item {
      display: flex; align-items: center; padding: 16px 18px;
      background: rgba(255,255,255,0.55);
      backdrop-filter: blur(12px);
      border-radius: 20px;
      border: 1px solid rgba(255,255,255,0.8);
      box-shadow: 0 3px 12px rgba(0,0,0,0.03);
    }
    .log-item:nth-child(1) { background: rgba(240,248,255,0.7); border-color: rgba(175,218,255,0.8); }
    .log-icon { width: 46px; height: 46px; border-radius: 50%; margin-right: 14px; box-shadow: 0 3px 10px rgba(0,0,0,0.08); flex-shrink: 0; overflow: hidden; border: 2px solid #fff; }
    .log-icon img { width: 100%; height: 100%; object-fit: cover; }
    .log-info { flex: 1; }
    .log-model { font-size: 15px; font-weight: 800; color: var(--text-dark); margin-bottom: 5px; display:flex; align-items: center; letter-spacing: -0.2px; }
    .token-badge { font-size: 11px; background: rgba(90,200,250,0.15); color: #007bb5; padding: 3px 9px; border-radius: 10px; margin-left: 8px; font-weight: 800; border: 1px solid rgba(90,200,250,0.3); }
    .log-meta { font-size: 12px; color: var(--text-light); display: flex; gap: 12px; font-weight: 600; align-items: center; }
    .log-quota { text-align: right; background: rgba(255,255,255,0.7); padding: 8px 14px; border-radius: 16px; border: 1px solid rgba(255,255,255,0.9); box-shadow: 0 2px 8px rgba(0,0,0,0.03); }
    .quota-val { font-size: 18px; font-weight: 800; color: var(--ios-indigo); font-family: __MONO__; letter-spacing: -0.5px; }
    .quota-lbl { font-size: 11px; color: var(--text-light); margin-top: 2px; font-weight: 700; }
    """
)


def get_common_css() -> str:
    return COMMON_CSS.replace("__CJK__", _FALLBACK_CJK).replace("__OSWALD__", _OSWALD).replace("__MONO__", _MONO)
