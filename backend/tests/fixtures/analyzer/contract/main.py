from helpers import notify

def double(value):
    return value + value

def choose(value):
    result = double(value)
    if result:
        return double(result)
    return result
