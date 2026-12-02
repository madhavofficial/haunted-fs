FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY brain ./brain
RUN python3 brain/sounds_gen.py

ENV HAUNTED_BRAIN_HOST=0.0.0.0
ENV HAUNTED_BRAIN_PORT=1337
ENV HAUNTED_LOWER_DIR=/haunted/lower
ENV HAUNTED_UPPER_DIR=/haunted/upper
ENV LM_STUDIO_URL=http://host.docker.internal:1234/v1

EXPOSE 1337
CMD ["python3", "brain/server.py"]
