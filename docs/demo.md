# DocMind demo | Check the source behind an answer

A full-time employee wants to know how much annual leave they receive.
A second question asks about dental coverage. The fictional handbook answers
only one of them. Follow the screenshots here or [run the demo locally](#run-it-locally).

## 1. Add a small library

In **Sources**, choose **HR** and upload the [staff handbook](../demo/Staff-Handbook.pdf).
Choose **Operations** and upload the [French](../demo/search/Atelier-Nord.txt)
and [English](../demo/search/Workshop-East.txt) maintenance logs together.
DocMind extracts the text locally and retains the originals.

![Local document catalog with the handbook and maintenance records](assets/library.png)

## 2. Inspect a passage before asking AI

Open **Search**, choose **Keyword** and enter `annual leave`. The passage
identifies **24 days**. Select **Open PDF at page 2** to check the original.
This step works without a language model or embedding weights.

![The highlighted leave allowance and the link to page 2](assets/search.png)

Try two nearly identical identifiers. `MN-047` finds the French log with a
12 June inspection. `MN-074` finds the English log with an 18 June inspection.
`MN-099` should have no matches in this library.

## 3. Verify a cited answer

With both local models ready, wait for the handbook to show **Indexed**.
In **Chat**, select **HR** and **Fast**, then enter the question below.

> How many days of annual leave do full-time employees receive?

Read the first source, which opens automatically. Compare the answer against the actual allowance on
page 2. The important checks are the number, employment condition and source
location. Wording can vary. A “shared words” badge indicates lexical overlap only.

![Local answer with the supporting handbook passage expanded](assets/answer.png)

## 4. Ask for a fact the handbook omits

Choose **Clear Chat**, confirm the **HR** scope and enter the next question.

> What is the dental insurance reimbursement limit?

The expected response is “I don't know based on the provided documents.”
The handbook contains no reimbursement limit. A retrieved passage can still
appear below a refusal. Check what the passage actually says before relying on it.

![DocMind declining to supply a missing reimbursement limit](assets/refusal.png)

## Run it locally

For search and previews only, start in a fresh checkout with Docker Compose v2.
The initial image build needs internet access. Use a dedicated project to keep
the sample separate from an existing library.

```sh
docker compose -p docminddemo up --build --wait --wait-timeout 240
docker compose -p docminddemo exec backend python -m scripts.account presenter --admin
```

Create the account once. Repeating the command resets its password. Sign in
at [the local web app](http://127.0.0.1:3000/login) and use the files under
`demo/`. Without embedding weights, **Partially indexed** is expected after
extraction. Stop the demo with `docker compose -p docminddemo down`.
Named volumes retain the sample and account.

For all four steps, follow the [native setup guide](setup.md) or
[provision the Docker models](deployment.md#provision-offline-inference).
For the dedicated Docker demo, include `-p docminddemo` after `docker compose`
in every command. Retry indexing under **Sources** if you added weights
after uploading files. The examples use the default categories and no reranker.

[Inspect the evaluation](evaluation.md) · [Review CPU timings](cpu-updates.md) · [Read the release notes](../CHANGELOG.md)
