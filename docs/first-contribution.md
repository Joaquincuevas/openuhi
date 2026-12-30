---
description: "Make your first open-source pull request from the browser: add your city's surface heat map to OpenUHI or pick a small task. Nothing to install."
---

# Your first pull request

Two paths. Both run in the browser: you need a GitHub account and nothing installed.

Want to see your city's map before you claim it?
[This notebook](https://colab.research.google.com/github/Joaquincuevas/openuhi/blob/main/examples/your_city.ipynb)
draws it and writes the YAML file for you.

## A. Add your city

1. **Claim it.** Find your city in a tracker:
   [Southern Cone](https://github.com/Joaquincuevas/openuhi/issues/108),
   [Brazil](https://github.com/Joaquincuevas/openuhi/issues/109),
   [Andes](https://github.com/Joaquincuevas/openuhi/issues/110) or
   [Mexico, Central America and Caribbean](https://github.com/Joaquincuevas/openuhi/issues/111).
   Comment on the tracker: `I'd like Rosario` (with your city). A bot assigns you the city issue.
   Not listed? [Open a city issue](https://github.com/Joaquincuevas/openuhi/issues/new?template=nueva-ciudad.yml)
   and comment `/take` on it; write its YAML following [Add your city](add-city.md).
2. **Create the file.** Open
   [a new file in the cities folder](https://github.com/Joaquincuevas/openuhi/new/main/src/openuhi/cities)
   (if GitHub shows **Fork this repository**, click it). Name it exactly as the tracker does, for example
   `rosario.yaml`, and paste the YAML from your city issue.
   [What each field means](add-city.md).
3. **Open the pull request.** Click **Commit changes**, then **Propose changes**, then
   **Create pull request**. In the description, complete the `Closes #` line with the number of your city issue.
4. **See your map.** On your pull request, open **Checks → City preview**. The summary shows the
   scenes found and the main figures; `map.png` and `map.html` are in the run's artifacts.
   These are **surface temperatures** seen by satellite, not air temperatures.
   Fewer than 3 scenes? The summary says what to change. Edit the file in the same branch and the
   preview runs again.

## B. Fix a code or docs issue

1. Pick a free
   [`good first issue`](https://github.com/Joaquincuevas/openuhi/issues?q=is%3Aissue%20state%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee)
   and comment `/take`.
2. Open a [Codespace](https://codespaces.new/Joaquincuevas/openuhi): the dependencies install on
   their own (it uses your GitHub Codespaces quota).
3. Make the change and run `ruff check src tests` and `python -m pytest -q`.
4. Commit from the **Source Control** panel (GitHub offers to create your fork) and open the pull
   request with `Closes #N`.

## What happens next

- Until your first contribution is merged, a maintainer must approve the checks before they run,
  possibly again after each new commit. Your map appears after that approval.
- You hold one issue at a time until your first pull request is merged.
- An assignment with no activity for 7 days is released.
- The public [city maps](gallery.md) are regenerated after the merge, not right away.
