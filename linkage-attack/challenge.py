"""Answer 7: a unique match that names the WRONG person."""
import attack

roll = [
    {"name": "Ana", "zip": "80903", "dob": "1962-07-21", "sex": "F"},
    {"name": "Ben", "zip": "80904", "dob": "1970-01-01", "sex": "M"},
]

# Zoe is a patient who never registered, but she shares Ana's zip, dob and sex.
release = [{"zip": "80903", "dob": "1962-07-21", "sex": "F", "diagnosis": "asthma"}]

got = attack.link(release, roll, ("zip", "dob", "sex"))
print("link says:", got, "| truth: Zoe")
assert got == ["Ana"], got
print("unique in the roll, but the wrong person")