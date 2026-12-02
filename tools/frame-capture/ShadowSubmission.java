package lumenweave.bench;

import lumenweave.capture.runtime.GpuStageProfiler;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(targets = "net.irisshaders.iris.shadows.ShadowRenderer", remap = false)
public abstract class ShadowSubmission {
    @Inject(method = "renderShadows", at = @At(value = "INVOKE",
        target = "Lnet/irisshaders/iris/mixin/LevelRendererAccessor;invokeSetupRender(Lnet/minecraft/class_4184;Lnet/minecraft/class_4604;ZZ)V"))
    private void lumenweave$beginSetup(CallbackInfo callback) {
        GpuStageProfiler.begin("shadow_setup");
    }

    @Inject(method = "renderShadows", at = @At(value = "INVOKE", shift = At.Shift.AFTER,
        target = "Lnet/irisshaders/iris/mixin/LevelRendererAccessor;invokeSetupRender(Lnet/minecraft/class_4184;Lnet/minecraft/class_4604;ZZ)V"))
    private void lumenweave$endSetup(CallbackInfo callback) {
        GpuStageProfiler.end();
    }

}
