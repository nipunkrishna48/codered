"""Labeled Python fixture. This file is data; never execute it."""
import os

COUNT = 0
label: str = "x"
items = []
items = [1]


def helper():
    return 1


async def fetch(url, /, timeout=1, *args, key=None, **opts):
    return url


def outer():
    def helper():
        return 2

    value = 1
    value = 2
    return helper


class Greeter:
    species = "human"
    kind: str

    def __init__(self, name):
        self.name = name
        self.tags = []

    def helper(self, punct="!"):
        return punct

    async def greet(self):
        return self.name

    @property
    def shout(self):
        return self.name.upper()


class Other:
    def helper(self):
        return 3


@decorator
def decorated():
    open("executed", "w")
