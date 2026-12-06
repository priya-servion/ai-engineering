import os

# Read a setting, with a safe default
env_name = os.environ.get("APP_ENV", "development")
print("Running in:", env_name)

# PATH is just a text list of folders
folders = os.environ["PATH"].split(os.pathsep)
print("PATH has", len(folders), "folders")
