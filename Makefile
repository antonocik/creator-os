.PHONY: install test demo doctor skills site clean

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

site:
	PYTHONPATH=src python3 -m creator_os.cli site --out docs

clean:
	rm -rf runs .pytest_cache **/__pycache__
