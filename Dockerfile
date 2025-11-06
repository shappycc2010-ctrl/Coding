FROM python:3.11-slim
RUN groupadd -r worker && useradd -r -g worker -m worker
WORKDIR /work
RUN pip install --no-cache-dir pytest
USER worker
ENTRYPOINT ["python"]