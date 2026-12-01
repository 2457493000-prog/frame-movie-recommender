#!/bin/zsh
# AI-assisted macOS launcher for the FRAME course project.
set -eu
cd -- "${0:A:h}"
server=(-m streamlit run app.py --server.address 127.0.0.1 --server.port "${STREAMLIT_SERVER_PORT:-8501}" --server.headless false)

# Finder can start the app through its saved Conda interpreter even without conda on PATH.
if [[ -r .frame-python ]]; then
  python_bin="$(<.frame-python)"
  if [[ -x "$python_bin" && -f "${python_bin:h:h}/conda-meta/history" ]]; then
    exec "$python_bin" "${server[@]}"
  fi
fi
# A prefix created by earlier versions of the README is also a usable Conda environment.
if [[ -f .venv/conda-meta/history && -x .venv/bin/python ]]; then
  exec .venv/bin/python "${server[@]}"
fi

for conda_bin in "${CONDA_EXE:-}" "${commands[conda]:-}" /opt/miniconda3/bin/conda /opt/anaconda3/bin/conda "$HOME/miniconda3/bin/conda" "$HOME/miniforge3/bin/conda"; do
  if [[ -x "$conda_bin" && -f "$conda_bin" ]]; then
    exec "$conda_bin" run --no-capture-output -n p4ml python "${server[@]}"
  fi
done
print -u2 'Conda could not be found. Follow the README to set up p4ml, or run python -m streamlit run app.py in a terminal with p4ml activated.'
exit 1
