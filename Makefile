.PHONY: run test bench clean

run:
	pytest -v tests/
	python3 benchmarks/run_demo.py

test:
	pytest -v tests/

bench:
	python3 benchmarks/run_demo.py

clean:
	rm -rf __pycache__ .pytest_cache build dist *.egg-info
