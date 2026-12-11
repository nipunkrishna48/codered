def finish():
    pass

def go():
    finish()

class Worker:
    @staticmethod
    def ping():
        go()
    def use(self):
        self.touch()
    def touch(self):
        pass
