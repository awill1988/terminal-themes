{
  lib,
  stdenvNoCC,
  python3,
  fzf,
  tmux,
  makeWrapper,
  ruff,
}:
let
  python = python3.withPackages (p: [ p.pyyaml ]);
in
stdenvNoCC.mkDerivation {
  pname = "terminal-themes";
  version = "0.1.0";
  src = ./.;
  nativeBuildInputs = [ makeWrapper ];
  nativeCheckInputs = [
    python
    ruff
  ];
  doCheck = true;
  checkPhase = ''
    ruff check .
    python -m unittest -v
  '';
  installPhase = ''
    install -Dm644 themes.py $out/lib/themes.py
    makeWrapper ${python}/bin/python $out/bin/theme-switch \
      --prefix PATH : ${
        lib.makeBinPath [
          fzf
          tmux
        ]
      } \
      --add-flags "$out/lib/themes.py"
  '';
  meta.mainProgram = "theme-switch";
}
