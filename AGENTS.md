# AGENTS.md

pvrender.py is a stand-alone command-line tool that renders ParaView state files. It is copied
into other projects without this repository and used by engineers and AI agents.

## Code

- Keep pvrender.py a single file that requires only ParaView and the Python standard library.
  Plain Python must be able to import it, for `--help` and the unit tests.
- Reuse the existing helpers. The comment below the module docstring describes the structure and
  how to add an option.
- Do not create proxies when inspecting a state; see "Pipeline inspection" in pvrender.py.
- Report invalid input as "error: ..." with a non-zero exit code, before loading the state if
  possible. Report ignored or adjusted settings as "warning: ...".

## Documentation

- The module docstring is the complete manual. Update it and the tables in README.md with every
  change of an option.
- Write concise technical reference text: exact conditions, ParaView terms, one term per concept.
  No colloquial or vague wording, no advice on common sense.
- Verify statements about behaviour in the code or with a test render.
- Docstrings and comments describe the current code only, not its history or motivation.
- At most 100 characters per line in pvrender.py; ASCII only.

## Tests

- Unit tests, a few seconds: `python -m pytest -m "not integration"`
- Full suite, about 35 minutes, requires pvbatch on the PATH: `python -m pytest`
- Run the full suite after changes to the code of pvrender.py. For documentation, the unit tests
  are sufficient.
- Add a test that fails without the change for every fix and new option.
