"""Kit's toolbox: every tool Claude may use, in one place for the server and scripts."""

from kit_server.storage.notebook import NotebookStore
from kit_server.tools.base import Toolbox
from kit_server.tools.find_datasheet import make_find_datasheet
from kit_server.tools.flag_safety import make_flag_safety
from kit_server.tools.highlight import make_highlight
from kit_server.tools.notebook import make_notebook_tools, notebook_context
from kit_server.tools.open_tab import make_open_tab
from kit_server.tools.timers import make_cancel_timer, make_set_timer

# Web searches one question may make: $0.01 each plus the results' tokens.
WEB_SEARCHES_PER_QUESTION = 2


def make_kit_toolbox(notebook: NotebookStore | None = None) -> Toolbox:
    """Kit's tools; the notebook ones only when there's a notebook (scripts run without)."""
    return Toolbox(
        tools=[
            make_flag_safety(),
            make_highlight(),
            make_find_datasheet(),
            make_open_tab(),
            make_set_timer(),
            make_cancel_timer(),
            *(make_notebook_tools(notebook) if notebook else []),
        ],
        web_searches_per_question=WEB_SEARCHES_PER_QUESTION,
        context=(lambda: notebook_context(notebook)) if notebook else None,
    )
