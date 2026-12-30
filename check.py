"""Run by the installers: whether the engine starts on this computer, and on what."""
import host

host.ready()
import mlx.core as mx

a = mx.random.normal((512, 512))
mx.eval(a @ a)
print("graphics" if mx.default_device() == mx.Device(mx.gpu) else "processor")
