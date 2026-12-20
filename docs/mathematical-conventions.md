# Spatial Mathematical Conventions (`v0.3.0`)

All spatial modules in `esl.spatial` enforce one consistent set of mathematical conventions:

1. **Vector Representation:** Column vectors $p \in \mathbb{R}^3$.
2. **Active Rotations & Rigid Frame Transformations:**
   - Single-frame active vector rotation: $v' = R\,v$ (positive $+90^\circ$ right-handed rotation about $+Z$ maps $(1,0,0)^T \to (0,1,0)^T$).
   - Rigid transformation from `source_frame` to `target_frame`:
     $$p_{\text{target}} = R_{\text{target},\,\text{source}}\,p_{\text{source}} + t_{\text{target},\,\text{source}}$$
     - Applies $R p + t$ to `VectorCategory.SPATIAL_POINT`.
     - Applies $R v$ (translation-invariant) to `FREE_VECTOR`, `DISPLACEMENT`, `DIRECTION`, `POLAR`, and `AXIAL` vectors.
   - Composition: $T_{C,A} = T_{C,B} \circ T_{B,A}$ (`T_bc.compose(T_ab)`).
   - Inverse: $R_{A,B} = R_{B,A}^T$, $t_{A,B} = -R_{B,A}^T t_{B,A}$.
3. **Quaternions:** Scalar-last `[x, y, z, w]` ordering (`convention="xyzw"`), matching `scipy.spatial.transform.Rotation.as_quat(scalar_first=False)`. Unit-norm validation tolerance is `atol = 1e-9`. Physical orientation equality (`is_equivalent`) treats $q$ and $-q$ as identical.
4. **Euler Angles:** Explicit 3-axis sequence (`"ZYX"`, `"XYZ"`, etc.), explicit `intrinsic: bool` (`True` = intrinsic, `False` = extrinsic), and explicit `unit` (`"rad"` or `"deg"`). Gimbal lock is detected when $|\cos\theta_2| \le 10^{-6}$ (Tait-Bryan) or $|\sin\theta_2| \le 10^{-6}$ (proper Euler).
5. **Handedness & Reflections:** `RotationMatrix` enforces $R^T R = I$ and $\det(R) = +1$ (`atol = 1e-9`). Reflection matrices ($\det = -1$) and handedness-changing frame transformations are explicitly rejected/unsupported in `v0.3.0`.
6. **Second-Order Cartesian Tensors:** Proper orthogonal similarity transformation $T' = R T R^T$. Symmetry metadata (`GENERAL`, `SYMMETRIC`, `DIAGONAL`) is validated on construction.
7. **Static Frame Graph:** `FrameGraph` resolves static rigid transformations via bounded BFS (`max_depth=16`) and rejects conflicting cycles or duplicate definitions. Time-dependent and geodetic transformations are deferred.
