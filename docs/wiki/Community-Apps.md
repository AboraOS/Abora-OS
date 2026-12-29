# Learn Nix

Launch **Learn Nix / NixOS** from the applications menu, or run `abora-learn`.

The course has six lessons with questions, saved completion and links to the
[Nix language tutorial](https://nix.dev/tutorials/nix-language) and
[NixOS manual](https://nixos.org/manual/nixos/stable/). Progress is private to
the user in `$XDG_STATE_HOME/abora`, defaulting to `~/.local/state/abora`.

Course completion offers a native-NixOS migration review checklist. It does
not remove ANIX, generate a replacement configuration, activate a system or
claim migration is safe without reviewing the machine's existing configuration.

The Abora Survey and its reminders were removed. The options
`abora.community.surveyUrl` and `abora.community.reminders` are still accepted
so older configurations keep building, but they do nothing.
