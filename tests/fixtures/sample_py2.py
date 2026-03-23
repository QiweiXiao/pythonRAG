"""Sample Python 2.7 code for testing."""


class OldStyleClass:
    """An old-style class in Python 2."""
    pass


class NewStyleClass(object):
    """A new-style class in Python 2."""
    
    __metaclass__ = type
    
    def __init__(self, name):
        self.name = name
    
    def get_name(self):
        return self.name


class MetaClass(type):
    """A metaclass example."""
    
    def __new__(cls, name, bases, dct):
        return super(MetaClass, cls).__new__(cls, name, bases, dct)


class UsingMeta(object):
    """Class using metaclass."""
    __metaclass__ = MetaClass


def old_print():
    print "Hello, Python 2!"


def old_exception_handling():
    try:
        do_something()
    except Exception, e:
        print "Error:", e


def old_raise():
    raise ValueError, "Something went wrong"


def use_xrange():
    for i in xrange(10):
        print i


def use_raw_input():
    name = raw_input("Enter your name: ")
    return name


def use_unicode():
    text = unicode("hello")
    return text


def use_basestring():
    if isinstance("hello", basestring):
        return True
    return False


EXEC_CODE = """
x = 1
exec "y = 2"
"""
