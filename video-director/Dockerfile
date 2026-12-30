FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NAUM_DIRECTOR_ROOT=/projects
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy==2.3.5 Pillow==11.3.0 mcp==1.26.0
RUN groupadd --gid 10001 director && useradd --uid 10001 --gid 10001 --no-create-home director && mkdir /projects && chown 10001:10001 /projects
WORKDIR /app
COPY render.py director_pro.py project_store.py mcp_server.py autocut.py motion3d.py test_store.py test_mcp.py demo.json demo-pro.json /app/
USER 10001:10001
ENTRYPOINT ["python","/app/mcp_server.py"]
