# src/podtranscribe/runners/base.py
from abc import ABC, abstractmethod


class Runner(ABC):
    name: str = "base"

    @abstractmethod
    def run(self, prompt: str):
        ...
