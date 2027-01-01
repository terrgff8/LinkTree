import sys
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

ROOT = Path(__file__).parent.parent
SOURCE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / 'ig-posts' / 'fonts' / 'src' / 'LINESeedTW_TTF_Rg.ttf'
TARGET = ROOT / 'assets' / 'fonts' / 'seed.woff'

text = ''.join((ROOT / f).read_text(encoding='utf-8') for f in ('index.html', 'js/profile.js'))
chars = {ord(c) for c in text if ord(c) > 0x2000}
font = TTFont(SOURCE)
missing = ''.join(chr(c) for c in sorted(chars - set(font.getBestCmap())))

options = Options()
options.flavor = 'woff'
options.name_IDs = ['*']
options.layout_features = ['*']
subsetter = Subsetter(options)
subsetter.populate(unicodes=chars)
subsetter.subset(font)
font.flavor = 'woff'
TARGET.parent.mkdir(parents=True, exist_ok=True)
font.save(TARGET)
sys.stdout.reconfigure(encoding='utf-8')
print(TARGET.name, len(chars), 'chars', TARGET.stat().st_size // 1024, 'KB', 'missing:', missing or 'none')
