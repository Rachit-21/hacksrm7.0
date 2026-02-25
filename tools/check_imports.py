import sys
from pathlib import Path
import importlib

# Ensure project root is on sys.path so `modules` can be imported when
# running this script from the `tools/` directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

names = [
    'modules.ask_question',
    'modules.listen',
    'modules.speech_to_text',
    'modules.storage',
    'modules.speak',
    'modules.analysis',
]
for n in names:
    importlib.import_module(n)
    print('Imported', n)
print('All imports OK')
