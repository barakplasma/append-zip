import os

from hypothesis import settings

settings.register_profile("extended", max_examples=200)
settings.load_profile(os.environ.get("APPENDZIP_HYPOTHESIS_PROFILE", "default"))
