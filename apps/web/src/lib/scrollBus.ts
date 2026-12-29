/**
 * Zero-React-rerender scroll velocity & pointer telemetry bus.
 * Lenis writes directly to this mutable singleton at 60fps; Three.js WebGL shaders
 * read `scrollVelocity` and `pointer` directly inside `requestAnimationFrame`.
 */
export const motionBus = {
  scrollY: 0,
  scrollVelocity: 0,
  smoothVelocity: 0,
  pointerX: 0,
  pointerY: 0,
  smoothPointerX: 0,
  smoothPointerY: 0,
};

export function stepMotionBus(): void {
  motionBus.smoothVelocity += (motionBus.scrollVelocity - motionBus.smoothVelocity) * 0.09;
  motionBus.scrollVelocity *= 0.9;
  motionBus.smoothPointerX += (motionBus.pointerX - motionBus.smoothPointerX) * 0.065;
  motionBus.smoothPointerY += (motionBus.pointerY - motionBus.smoothPointerY) * 0.065;
}
