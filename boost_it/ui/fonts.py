"""Font sizes for the whole UI.

Every hard-coded font size in the app goes through fs(), so text size is decided here:

  * TEXT_MIN    nothing you read or click is smaller than this (was 8-9pt in places)
  * SMALL_MIN   floor for deliberately small, uppercase or badge text
                (section headings, stat-card labels, count badges, severity pills)
  * TEXT_BOOST  added to every size; raise it by 1 to make all text one point bigger
"""

TEXT_MIN = 10
SMALL_MIN = 9
TEXT_BOOST = 0


def fs(pt, small=False):
    """Return the font size to use for a design size of `pt` points."""
    return max(int(pt), SMALL_MIN if small else TEXT_MIN) + TEXT_BOOST


def cfs(pt, small=False):
    """fs() for CustomTkinter widgets.

    Tk reads a font size as points, but CustomTkinter reads it as pixels (it passes
    -size to Tk). The same number therefore came out about 25% smaller on CTk
    buttons and entries than on plain labels. cfs() converts the point size to the
    equivalent pixels at 96 DPI; CTk then applies its own display scaling on top,
    as Tk does for points.
    """
    return round(fs(pt, small) * 96 / 72)
