FROM python:3.11-slim

# Deterministic, offline-friendly RE harness for the RoboMaster white-box work.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /work

COPY tools/requirements.txt /work/tools/requirements.txt
RUN pip install --no-cache-dir -r /work/tools/requirements.txt

# Inputs (scripts + security binaries + firmware images) are bind-mounted or
# copied in by the launcher; the image only pins the toolchain.
CMD ["python3", "-u", "tools/re_job.py", "--all"]
