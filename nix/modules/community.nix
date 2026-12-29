{ lib, pkgs, ... }:
let
  source = if builtins.pathExists ./community.py then ./community.py
    else ../../scripts/support/abora-community.py;
  python = pkgs.python3.withPackages (ps: [ ps.pygobject3 ]);
  giPath = lib.makeSearchPath "lib/girepository-1.0" (with pkgs; [
    gtk4 libadwaita glib gdk-pixbuf (lib.getLib pango) harfbuzz graphene cairo gobject-introspection
  ]);
  libraryPath = lib.makeLibraryPath (with pkgs; [ gtk4 libadwaita glib gdk-pixbuf cairo ]);
  command = name: mode: pkgs.writeShellScriptBin name ''
    export GI_TYPELIB_PATH="${giPath}''${GI_TYPELIB_PATH:+:$GI_TYPELIB_PATH}"
    export LD_LIBRARY_PATH="${libraryPath}''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export GSK_RENDERER="''${GSK_RENDERER:-cairo}"
    # The light-theme session setup exports GTK_THEME=Adwaita for older GTK
    # apps; libadwaita apps then lose their own styling, so don't pass it on.
    unset GTK_THEME
    exec ${python}/bin/python3 ${source} ${mode} "$@"
  '';
  learn = command "abora-learn" "learn";
  # xdg.desktopEntries is a home-manager option; NixOS needs real desktop files.
  learnDesktop = pkgs.makeDesktopItem {
    name = "org.abora.LearnNix";
    desktopName = "Learn Nix / NixOS";
    exec = "${learn}/bin/abora-learn";
    icon = "help-browser";
    categories = [ "Education" ];
  };
in {
  # The Abora Survey and its reminders were removed. These options are kept,
  # hidden and unused, so configurations that still set them keep building.
  options.abora.community = {
    surveyUrl = lib.mkOption {
      type = lib.types.str;
      default = "";
      visible = false;
      description = "Unused: the Abora Survey was removed.";
    };
    reminders = lib.mkOption {
      type = lib.types.bool;
      default = false;
      visible = false;
      description = "Unused: the Abora Survey was removed.";
    };
  };
  config = {
    environment.systemPackages = [ learn learnDesktop ];
    environment.etc = {
      "abora/community.py".source = source;
      "abora/community.nix".source = ./community.nix;
    };
  };
}
