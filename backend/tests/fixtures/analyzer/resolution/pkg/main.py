from .lib import go as run, Worker
import pkg.lib as tools
import vendorlib
import nowhere
from shared import twin
from .api import exported

class Child(Worker):
    pass

def start(w: Worker):
    run(); run()
    tools.go()
    Worker()
    Worker.ping()
    w.touch()
    w.unknown()
    twin()
    lonely()
    callbacks[0]()
    def inner():
        inner()
    inner()

def shadow(run):
    run()

def via_api():
    exported()
