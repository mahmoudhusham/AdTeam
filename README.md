# AdTeam

A desktop app where a team of AI agents plans a whole marketing campaign for your product, on your own computer.

You describe a product. The agents write the brief, research, strategy, ad ideas, ads, a short video, a media plan,
partner and PR ideas and a compliance check, then run a simulated launch. Local models through Ollama are the default;
cloud models are optional.

## Pictures

**The team: 17 marketing roles, run by 11 agents**

![The AdTeam screen showing the eleven agents](docs/pictures/team.png)

**The ads they write, previewed in a phone frame**

![Ad previews for the GlowBrew demo campaign](docs/pictures/ads.png)

**The simulated launch, with ranges and what-if sliders**

![Simulated results for the GlowBrew demo campaign](docs/pictures/results.png)

GlowBrew is a made-up sample product. All results are simulated estimates, not real campaign data.

## Run it

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node LTS (to build the interface) and
[Ollama](https://ollama.com).

```bash
uv sync --all-extras
ollama pull qwen3.5:4b
npm --prefix frontend ci
npm --prefix frontend run build
uv run adteam serve --open-browser
```

To try the whole pipeline without an AI model (uses canned answers):

```bash
uv run adteam run examples/glowbrew.yaml --llm fake
```

## Tests

```bash
uv run pytest -q
```

## More

- [User guide](docs/USER_GUIDE.md)
- [Full specification](SPEC.md)
- [Build log](BUILD_LOG.md)
- [11 agents vs 17 agents experiment](reports/team_experiment.md)
