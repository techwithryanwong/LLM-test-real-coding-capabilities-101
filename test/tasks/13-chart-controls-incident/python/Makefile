.PHONY: data vendor api sweep test

data:
	python3 -m fakevendor.data

vendor:
	python3 -m fakevendor 8801

api:
	python3 -m chartlab.api 8802

sweep:
	python3 tools/sweep.py

test:
	python3 -m unittest discover -s tests -t .
