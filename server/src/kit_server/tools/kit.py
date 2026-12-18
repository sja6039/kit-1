"""Kit's toolbox: every tool Claude may use, in one place for the server and scripts."""

from kit_server.tools.base import Toolbox
from kit_server.tools.find_datasheet import make_find_datasheet
from kit_server.tools.flag_safety import make_flag_safety
from kit_server.tools.open_tab import make_open_tab

# Web searches one question may make: $0.01 each plus the results' tokens.
WEB_SEARCHES_PER_QUESTION = 2


def make_kit_toolbox() -> Toolbox:
    return Toolbox(
        tools=[make_flag_safety(), make_find_datasheet(), make_open_tab()],
        web_searches_per_question=WEB_SEARCHES_PER_QUESTION,
    )
