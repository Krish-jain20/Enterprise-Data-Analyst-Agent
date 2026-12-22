# Start here

1. Copy everything in this folder, **including the hidden `.claude` folder**, into the root of your project.
   - Mac: press Cmd+Shift+. to see hidden files. Windows: turn on View > Show > Hidden items.
2. Install Git, Docker Desktop, Python 3.12 and Node.js (current LTS).
3. In the project folder run `git init`, then `git add .` and `git commit -m "Project brief"`.
4. Download the Olist dataset from Kaggle (`olistbr/brazilian-ecommerce`) and put the CSV files in `data/raw/`.
5. Install unslop for this project only: from the project folder run
   `claude plugin install unslop --marketplace heydamir/unslop --scope local`
   (It is third-party. You can wait until the first web page exists.)
6. Open Claude Code in this folder. Run `/context all` and check that `CLAUDE.md` is listed under Memory files.
7. Paste prompt 1 from `PROMPTS.md`.

Never paste API keys into the chat. Put them in `.env` yourself.
