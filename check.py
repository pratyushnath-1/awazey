"""Run by the installers: whether the engine starts on this computer, and on what. The last line is the answer."""
import sys

import host

try:
    host.ready()
    import mlx.core as mx
    from mlx import nn

    a = mx.random.normal((512, 512))
    mx.eval(a @ a)
    # What the models do besides that. On an NVIDIA card these need more of NVIDIA's files than the line above.
    mx.eval(mx.compile(lambda x: mx.exp(-x) * 2 + 1)(a), a[mx.array([3, 1, 2])], nn.Conv1d(512, 8, 3)(a[None]), mx.fft.rfft(a),
            nn.QuantizedLinear.from_linear(nn.Linear(512, 64))(a))
    print("graphics" if mx.default_device() == mx.Device(mx.gpu) else "processor")
except Exception as e:
    print(f"{type(e).__name__}: {e}"[:600])
    print("failed")
    sys.exit(1)
