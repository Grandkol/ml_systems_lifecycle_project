from .api import create_app
from .config import VERSION
from .factory import build_rag

app = create_app(rag=build_rag(), version=VERSION)
