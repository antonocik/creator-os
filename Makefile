.PHONY: install test demo doctor skills clean

install:
	pip install -e .

test:
	python -m pytest

demo:
	creator-os run --topic "AI agents for solo founders" --offline --dry-run

doctor:
	creator-os doctor --probe

skills:
	scripts/install_skills.sh

clean:
	rm -rf runs .pytest_cache **/__pycache__
