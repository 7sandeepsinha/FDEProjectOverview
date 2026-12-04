"""The runtime_checkable trap: isinstance checks names, not signatures. mypy checks signatures.

Run from a Class 10 tree:
    python scratch/s4_wrong_shape.py
    MYPYPATH=src mypy scratch/s4_wrong_shape.py
"""

from meridian_workbench.ports import LlmClient


class WrongShape:
    name = "wrong"

    def complete(self, prompt: str) -> str:  # a str in, a str out: not the port's shape
        return "hello"


fake = WrongShape()
print("isinstance says:", isinstance(fake, LlmClient))


def use(client: LlmClient) -> str:
    return client.name


use(fake)
