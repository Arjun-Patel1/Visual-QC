FROM nvcr.io/nvidia/tritonserver:24.08-py3

# Strictly NO torch in Triton Python backend; install CuPy + NumPy/Pillow only
RUN pip install --no-cache-dir cupy-cuda12x==13.3.0 numpy==1.26.4 pillow==10.4.0

COPY services/triton_model_repo /models
