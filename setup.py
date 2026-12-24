import setuptools

with open("README.md", encoding="utf-8") as fh:
    long_description = fh.read()

setuptools.setup(
    name="midi2voice",
    version="2.0.0",
    author="Mathias Gatti",
    author_email="mathigatti@gmail.com",
    description="Singing synthesis from MIDI file",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/mathigatti/midi2voice",
    packages=["midi2voice"],
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    install_requires=["cmudict", "mido", "numpy", "onnxruntime"],
    extras_require={"sinsy": ["Pyphen", "pypinyin", "requests"]},
    python_requires='>=3.9',
)
