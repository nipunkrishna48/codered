import alpha as a, beta
from ..support import work as run
from . import helpers
from flags import *

@api.register("/example", enabled=True)
def worker(value=make()):
    from nested import task
    café = run(value); run(value)
    return obj.send(task(café), key="private-fixture-value", *items, **options)
