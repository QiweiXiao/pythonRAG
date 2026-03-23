# -*- coding: utf-8 -*-
"""Python 2.7 style code for testing."""

from __future__ import print_function

GLOBAL_VAR = 42


class OldStyleClass:
    """Old-style class (Python 2 only)."""
    
    def method(self):
        print "old style method"


class MetaClass(type):
    """A metaclass example."""
    
    def __new__(cls, name, bases, dct):
        dct['created_by_meta'] = True
        return super(MetaClass, cls).__new__(cls, name, bases, dct)


class BaseClass(object):
    """Base class with metaclass."""
    __metaclass__ = MetaClass
    
    def __init__(self, value):
        self.value = value
    
    def get_value(self):
        return self.value


class DerivedClass(BaseClass):
    """Derived class."""
    
    def __init__(self, value, extra):
        super(DerivedClass, self).__init__(value)
        self.extra = extra
    
    def get_value(self):
        return self.value * 2
    
    def get_extra(self):
        return self.extra


def helper_function(x, y):
    """A helper function."""
    return x + y


def process_data(data):
    """Process some data."""
    result = []
    for item in data:
        value = helper_function(item, 1)
        result.append(value)
    return result


def main():
    """Main entry point."""
    obj = DerivedClass(10, "extra")
    print obj.get_value()
    print obj.get_extra()
    
    data = [1, 2, 3, 4, 5]
    processed = process_data(data)
    print processed


if __name__ == "__main__":
    main()
