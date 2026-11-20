"""Small helpers the Library's block template uses (block.html), kept apart from hq.web so a test can draw blocks
without starting HQ."""
import re

NUMBER = re.compile(r"[-+−]?[$€£]?[\d,.]+[%kKmM]?")


def is_number(s) -> bool:
    """12e-4a: a table block's number cells line up on the right, as in the chat (hqBlock's num)."""
    return bool(NUMBER.fullmatch(str(s).strip()))


def add_to(env) -> None:
    """Give a Jinja environment what block.html needs."""
    env.tests["match_number"] = is_number
