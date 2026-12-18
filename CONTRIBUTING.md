# Contributing

Inventor on Linux is maintained mostly by one person, with the help of a
few contributors (see [Credits](README.md#credits)), and it should not
stay that small. If you use Inventor - or want to - and you have Linux, a
graphics card or a little time, you can help. You do not need to know
Wine: most of what moves this project forward is careful testing and
clear reports.

## What we are trying to achieve

Inventor on a Linux workstation that you can rely on for daily work:
installed from Autodesk's own download, licensed exactly as on Windows,
without a virtual machine and without hacks that break with the next
update. To get there, every problem is traced to its cause, fixed where
it is caused - usually in Wine, through
[winum](https://github.com/Harvi654/winum) - and written down so that
anyone can repeat the steps and check the result.

## Ways to help

**Test.** Install Inventor with this project on your machine and tell us
how it went: which distribution, desktop, graphics card and driver, and
what worked and what did not. A report that "everything works" on a
setup we have not seen is as valuable as a bug report. Parts that need
testers most are marked *Testing* in the README's
[What works](README.md#what-works) table: Weldments, Tube & Pipe, Cable &
Harness, Inventor Studio, Inventor Nastran, the Vault client, GPU ray
tracing, languages other than English, and machines we have not seen
(NVIDIA-only, Intel-only, laptops, other distributions).

**Report problems well.** [Open an issue](../../issues/new/choose) with:
- distribution, desktop (and Wayland or X11), graphics card and driver
  version;
- the Inventor release and its graphics driver (Application Options >
  Hardware: DirectX 11 or DirectX 12) - several drawing problems happen
  only with one of them;
- exact steps, what you expected and what happened; a screenshot helps;
- the report file from `bash ~/inventor-on-linux/scripts/report.sh`
  (or `--install` after a failed installation) - read it before you
  send it;
- otherwise *filtered* output - the last lines of a log or a `grep` -
  never a whole log.

**Compare with Windows.** If you have Inventor on Windows as well, the
same steps there tell us whether a behaviour is a Wine difference or
simply how Inventor works. That comparison has settled more questions in
this project than anything else.

**Improve the documentation.** If a step was unclear to you, it is
unclear to others. Corrections, missing steps and better explanations
are welcome as pull requests.

**Develop.** The work is split across several repositories:
- this one - the installer, launcher and prefix setup shared by all
  products (Inventor, AutoCAD, later Revit), and Inventor's findings;
- [AutoCAD on Linux](https://github.com/Harvi654/Autodesk-AutoCAD-on-Linux) -
  AutoCAD findings, notes and tools;
- [winum](https://github.com/Harvi654/winum) - Wine with the fixes the
  programs need, each with a test;
- [Autodesk-Inventor-for-Nix](https://github.com/krokosik/Autodesk-Inventor-for-Nix) -
  releases of the NixOS package, maintained by @krokosik (the flake
  itself is `flake.nix` and `nix/` here).

Read the repository's `README.md` and `AGENTS.md` first (and
`nix/AGENTS.md` for Nix work); `git log` says why things are the way
they are.

## How we work

The same standard applies to everyone, people and AI assistants alike.

**Evidence first.** A change starts from something observed and
reproducible: a log line, a crash address, a measurement. Guesses are
fine as hypotheses; they are written down as such and tested.

**Fix the cause, in Wine first.** When Wine behaves differently from
Windows, the fix belongs in winum, with a test. A workaround in the
installer (an installer step, a migration, a launcher setting) is the
exception, used only when a Wine fix is not feasible, and its
documentation says why. Settings that are this project's own choices
(overrides, add-ins, fonts) are not workarounds and belong here.

**Test against Windows.** A Wine fix comes with a test whose expected
values were measured on real Windows 10, not taken from documentation or
guessed. It must pass there before it counts. It is then checked against
Wine's existing tests, reviewed by someone who did not write it, and
tried in the program that needed it. `AGENTS.md` here and in winum
describes these validation levels (L0-L5).

**Prefixes change only through migrations.** Every change to what an
installed Wine prefix gets is a new numbered file in
`scripts/lib/migrations/`, never an edit of an old one and never a change
made only in `finish-install.sh` - so existing installations get it as
well as new ones. `tests/test_migrations.py` guards it.

**Downloads are pinned.** Everything the installation downloads (Wine,
DXVK, vkd3d-proton, ...) has a fixed version and a SHA-256 checksum.
Something new that it downloads is named in the pull request
("new download: ..."), because the Nix build has no network and needs it
too.

**Write it down.** Every finding gets a short write-up in
`docs/arch-hyprland.md`: the symptom as the user saw it, the cause, the
fix, the commands to reproduce it, and what is still open. Results are
recorded with the versions and the graphics setup they were measured
with. The README's status table is updated where the topic appears.

**Stop after three rounds.** If three attempts do not bring a problem
closer, write down the state and the best hypothesis, and move on. A
clear note is more useful than a fourth guess.

**Clean room.** Observe programs from the outside only: Wine's debug
channels, logs, crash addresses. No disassembly, no Microsoft or Autodesk
binaries, nothing copied out of Windows. Microsoft's public
documentation may be read to understand an API, but its text is not
copied.

**Respect Autodesk's licensing.** This project does not change, bypass
or investigate Autodesk's licensing or copy protection. The goal is that
Autodesk's own licensing works under Wine as it does on Windows.

## What never goes into an issue, a pull request or a commit

- Autodesk software, installers or media;
- serial numbers, licence data, sign-in tokens or session URLs
  (`adskidmgr://...`, ODIS `.info` files, IdServices logs);
- whole logs, registry exports (`registry/*.reg`), Process Monitor
  captures;
- personal data: names, e-mail addresses, home paths, account names on
  screenshots. Replace your user name in paths with `USER`.

## How AI is used here

This project is developed openly with AI assistants (Claude by Anthropic,
Codex by OpenAI). They help trace problems, write code, Wine patches and
tests, and draft documentation. That is said plainly, in commits and in
each patch, because it is how the work is actually done.

AI changes nothing about the standard above:
- every result is tested by a person on a real machine; nothing is
  accepted because an assistant said it works;
- a Wine patch written by one assistant is reviewed in full by another
  (or by a person) before it is used;
- expected values come from measurements on Windows, never from what a
  model believes Windows does;
- commits made with AI help end with a `Co-Authored-By:` line naming the
  assistant.

Wine itself does not accept AI-generated code, and we respect that: our
patches are **never** sent to Wine. What goes to Wine is a bug report in
words - what the application calls, what Wine returns, what Windows
returns, and a public test - so that Wine's developers can write their
own fix.

If you use AI for your contribution, that is welcome on the same terms:
say so, and show that it works. You do not have to be a programmer or be
able to explain what every line does - the maintainer is a mechanical
engineer, not a programmer. What matters is the evidence: what you
tested, on what setup, what the tests and the program showed, and what
you are not sure about. The tests, the review and the measurements on
Windows are what make a change trustworthy here.

## Pull requests

- Small and focused: one fix or one topic per pull request.
- Everything in English: code, comments, documents, commit messages.
- Commit subject in plain English; the body says *why*.
- Nothing is deleted: what is no longer current moves to `docs/archive/`
  (or `notes/archive/`).
- Run the checks before you open it:
  `bash -n scripts/*.sh scripts/lib/*.sh`, `python3 -m py_compile` on
  changed Python files, and `python3 -m unittest discover -s tests`.
- No pull request waits for a Nix test: @krokosik brings the flake up to
  date in batches. The CI Nix check must still be green before merging.
- Say what you tested and on what setup (and, for anything drawn on
  screen, with which graphics driver).

Questions and ideas are welcome as issues or in
[Discussions](../../discussions), even half-formed ones. Thank you for
helping.
