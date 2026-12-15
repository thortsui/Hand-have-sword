FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libidn2-0 libgomp1 libgl1 libegl1 libx11-6 libxext6 libxrender1 libusb-1.0-0 libglib2.0-0 libgfortran5 libtbb12 libxfixes3 libxi6 libxxf86vm1 libxkbcommon0 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy==1.26.4 scipy open3d
