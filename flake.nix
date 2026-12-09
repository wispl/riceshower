{
  description = "General Nix flake template for all languages!";
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    systems.url = "github:nix-systems/default";
  };

  outputs =
    {
      nixpkgs,
      systems,
      ...
    }:
    let
      forAllSystems =
        function:
        nixpkgs.lib.genAttrs (import systems) (
          system:
          function (
            import nixpkgs {
              inherit system;
              config.allowUnfree = true;
            }
          )
        );

      combineEnvs = envs: {
        packages = builtins.concatLists (map (e: e.packages or [ ]) envs);
        shellHook = builtins.concatStringsSep "\n" (map (e: e.shellHook or "") envs);
      };

      # Basic environment for embedded dev, the perfect environment for doom and despair
      embeddedEnv = pkgs: {
        packages = with pkgs; [
          # Basic tools
          gcc-arm-embedded
          clang-tools
          openocd
          cmake
          ninja
          gdb
          # valgrind

          # Unit testing
          ceedling

          # Platformio stuff
          # platformio

          # STM32 stuff
          # STM32cubemx spits like a thousand gunk into the home directoy so force
          # it into the fake home directory, of course this only works for my setup.
          (writeShellScriptBin "stm32cubemx" ''
            export HOME="$XDG_FAKE_HOME"
            export _JAVA_AWT_WM_NONREPARENTING=1
            export _JAVA_OPTIONS="''${_JAVA_OPTIONS} -Duser.home=''${XDG_FAKE_HOME}"
            exec ${pkgs.stm32cubemx}/bin/stm32cubemx "$@"
          '')
          stlink
          stlink-gui
        ];
        shellHook = ''
          export OPENOCD_PATH=${pkgs.openocd}
          export PLATFORMIO_CORE_DIR=$PWD/.platformio
        '';
      };

      # Basic environment for Rust, checking up on the borrow checker
      rustEnv = pkgs: {
        packages = with pkgs; [
          rustfmt
          clippy
          cargo
        ];
      };

      kubernetesEnv = pkgs: {
        packages = with pkgs; [
          # openshift
          kubernetes-helm
          argocd
          kubeseal
        ];
        shellHook = ''
          export KUBECONFIG=$XDG_CONFIG_HOME/kube
          export KUBECACHEDIR=$XDG_CACHE_HOME/kube
        '';
      };

      # Basic environment for Python, the slippery language
      pythonEnv = pkgs: {
        packages = with pkgs; [
          (python313.withPackages (
            python-pkgs: with python-pkgs; [
              pip
              pandas
              numpy
              matplotlib
              requests
              beautifulsoup4
              lxml
              statsmodels
              seaborn
              scikit-learn
              black
              aiolimiter
              aiohttp
              # ipykernel
              # jupytext
            ]
          ))
        ];
        # Maybe?
        # shellHook = ''
        # 	export PIP_PREFIX=$(pwd)/_build/pip_packages #Dir where built packages are stored
        # 	export PYTHONPATH="$PIP_PREFIX/${pkgs.python3.sitePackages}:$PYTHONPATH"
        # 	export PATH="$PIP_PREFIX/bin:$PATH"
        # 	unset SOURCE_DATE_EPOCH
        # '';
      };

      nodeEnv = pkgs: {
        packages = with pkgs; [
          pnpm
          typescript-language-server
          # Frontend
          # svelte-language-server
          # svelte-check
        ];
      };
    in
    {
      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell (combineEnvs [
          # Add envs like so
          (pythonEnv pkgs)

          # Or add your own stuff
          {
            packages = with pkgs; [ ];
          }
        ]);
      });
    };
}
