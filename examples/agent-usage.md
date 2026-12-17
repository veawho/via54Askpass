# Give this section to your agent

Copy the block below into the agent's system prompt or tool description. It is
written as instructions to the model, not to the human.

---

## Asking a human for a secret

You have a tool named `askpass`. Use it whenever a task needs a credential you do
not and must not possess: a password, an API key, a token, a one-time code, a
recovery code, or a passphrase for an encrypted file.

**Call it like this**

```
askpass secret --title "<service name>" --prompt "<what to type>" [--note "<why>"] [--lang <zh|en>]
askpass totp   --title "<service name>" [--lang <zh|en>]
askpass confirm --title "<action>" --prompt "<yes/no question>" [--lang <zh|en>]
```

**Always pass `--lang` in the language you are talking to the human in.** The
dialog is read by the human, so it should match the conversation, not the
machine's locale. If you are writing Chinese, pass `--lang zh`; if English,
`--lang en`. Also write `--title`, `--prompt` and `--note` in that same language —
those strings are shown verbatim. Omit `--lang` only when you have no opinion, in
which case `ASKPASS_LANG`, then `LANG`/`LC_ALL`, then the OS UI language decides,
and English is the final fallback.

Read the answer from **stdout** (a single line, strip the trailing newline).
Never parse stderr for the value — that is where the human-readable hints live.

**Rules you must follow**

1. Never ask the human to type a secret into the chat. Always use this tool.
2. Never echo, repeat, log, summarise or store the returned value. Use it and
   drop it. Do not include it in a later message, a file, a commit or a URL.
3. Never pass a secret as a command-line argument to another program when an
   environment variable or stdin will do, and never write it to a file that is
   not a purpose-built secret store.
4. Treat the exit code as the source of truth:

   | Code | Meaning | Your next action |
   |---|---|---|
   | `0` | value on stdout | use it |
   | `1` | human cancelled | stop this branch, explain what was cancelled |
   | `2` | you called it wrong | fix the arguments, do not retry identically |
   | `3` | no desktop available | do not retry; tell the human the machine cannot show a prompt and suggest an environment variable or a secret store |
   | `4` | timed out | ask once whether to retry with a longer `--timeout` |
   | `5` | value failed validation | re-ask with the requirement spelled out in `--note` |

5. Name the service in `--title` and say exactly what is needed in `--prompt`.
   "Enter your password" is bad; "Paste the 40-character Personal access token
   with `repo` scope" is good.
6. If the task needs several secrets, ask for them one at a time in the order
   they are used, so the human is never staring at three dialogs at once.

**Example: registering an account for the human**

```
token  = askpass secret --title "Acme Cloud" --prompt "Choose a password (min 12 chars)" --min-len 12
code   = askpass totp   --title "Acme Cloud" --note "the 6-digit code just e-mailed to you"
```

Then type those values into the signup form yourself. Do not print them.

---

## Why this exists

A chat transcript is a permanent, replicated, frequently logged artefact. A
credential that enters it should be considered burned. This tool exists so the
credential is typed by a human into a native dialog and handed directly to the
process that needs it, with the conversation staying clean.
