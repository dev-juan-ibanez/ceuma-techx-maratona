# Imagem de sandbox para execução do código dos alunos.
# Build:  docker build -t maratona-runner:py3.11 backend/sandbox-image
# Em produção, fixe por digest: FROM python:3.11-alpine@sha256:<digest>
FROM python:3.11-alpine

# Remove pip/ensurepip (aluno não instala pacotes) e bits SUID/SGID (superfície de escalação).
RUN rm -rf /usr/local/lib/python3.11/site-packages/pip* \
           /usr/local/lib/python3.11/ensurepip \
           /usr/local/bin/pip* \
 && (find / -xdev -perm /6000 -type f -exec chmod a-s {} + 2>/dev/null || true)

COPY runner.py /opt/runner/runner.py
RUN chmod 0555 /opt/runner /opt/runner/runner.py

# O runner roda como root DENTRO do container (com capabilities mínimas) apenas para poder
# rebaixar o código do aluno para `nobody` e matar processos remanescentes.
USER 0:0
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/python3", "-I", "-B", "/opt/runner/runner.py"]
