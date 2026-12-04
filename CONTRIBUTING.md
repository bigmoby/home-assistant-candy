# Contributing

Thanks for helping with this integration! Every bug report, test on a new appliance and pull request is welcome.

## Before you start

- For a bug or a new appliance, please open an issue first using one of the issue forms. This way we can agree on the fix before you write code.
- For small fixes (typos, docs, an obvious one-line bug), you can open a pull request directly.

## Development setup

```bash
make setup               # create the venv and install all dependencies
make pre-commit-install  # run the checks automatically on every commit
```

Before opening a pull request, please run:

```bash
make lint   # ruff + ty type checking
make test   # all tests
```

All checks must pass. If you add a feature or fix a bug, please add or update the tests.

## Pull requests

- Keep each pull request small and about one thing.
- Explain what you changed and why, in simple words.
- If you tested on a real appliance, write the model in the pull request.

## Using AI tools

**Using AI assistants (Claude, Copilot, ChatGPT and others) is absolutely allowed.** Use them as much as you like.

It's only a matter of responsibility: **the author of a commit or a pull request is the only one responsible for it**, not the tool that helped write it. So:

1. **You must understand every line you send.** You should be able to answer questions about your change during the review.
2. **You must test it.** Run the checks and the tests, and if possible try the change on your appliance.
3. **No AI signatures in commits or pull requests.** Please remove lines like `Co-Authored-By: Claude ...`, links to AI sessions, or "Generated with ..." before you push. An AI can't be responsible for a change, so only the people who are should sign it.

Pull requests that look generated and never tested may be closed without a full review. Again, this is not about the tool: it's about who takes responsibility for the change.

## Questions

If something is not clear, just ask in an issue. Thanks again!
