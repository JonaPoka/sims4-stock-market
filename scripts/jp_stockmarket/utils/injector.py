"""Safe monkey-patching of game functions.

    @inject_to(SomeClass, "method_name")
    def _my_patch(original, self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        ...
        return result

The original is always called first by convention so other mods' patches keep working.
Exceptions in your patch are logged and swallowed: a mod bug must never break the game.
"""
import functools
import inspect

from jp_stockmarket.utils.log import logger


def inject(target_function, new_function):
    @functools.wraps(target_function)
    def _inject(*args, **kwargs):
        try:
            return new_function(target_function, *args, **kwargs)
        except Exception:
            logger.exception("patch {} failed; falling back to original", new_function.__name__)
            return target_function(*args, **kwargs)

    return _inject


def inject_to(target_object, target_function_name):
    def _wrap(new_function):
        target = getattr(target_object, target_function_name)
        if inspect.isclass(target_object) and isinstance(inspect.getattr_static(target_object, target_function_name), (classmethod, staticmethod)):
            raise TypeError("use inject_to_classmethod for classmethods/staticmethods")
        setattr(target_object, target_function_name, inject(target, new_function))
        return new_function

    return _wrap


def inject_to_classmethod(target_class, target_function_name):
    def _wrap(new_function):
        original = getattr(target_class, target_function_name)  # bound to class

        def _patched(cls, *args, **kwargs):
            try:
                return new_function(original, cls, *args, **kwargs)
            except Exception:
                logger.exception("patch {} failed; falling back to original", new_function.__name__)
                return original(*args, **kwargs)

        setattr(target_class, target_function_name, classmethod(_patched))
        return new_function

    return _wrap
