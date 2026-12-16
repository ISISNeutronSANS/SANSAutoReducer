# Scientific Models: SANSAutoReducer

## 1. Governing Scientific Principles & Equations

SANSAutoReducer automates data reduction for Small-Angle Neutron Scattering (SANS) time-of-flight (TOF) diffractometers at the ISIS Neutron and Muon Source (`LARMOR`, `SANS2D`, `LOQ`, and `ZOOM`).

### 1.1 Momentum Transfer ($\vec{Q}$)
In elastic neutron scattering, the magnitude of the scattering vector $Q$ is given by:

$$Q = |\vec{Q}| = \frac{4\pi}{\lambda}\sin(\theta)$$

where:
- $\lambda$ is the neutron de Broglie wavelength ($\text{Å}$), determined from time-of-flight $t$ over flight path length $L$: $\lambda = \frac{h t}{m_n L}$.
- $2\theta$ is the full scattering angle between incident and scattered beam vectors.
- $Q$ is reported in units of inverse Angstroms ($\text{Å}^{-1}$).

For 2D scattering representations ($I(Q_x, Q_y)$):

$$Q_x \approx \frac{2\pi}{\lambda}\frac{x}{L_2}, \quad Q_y \approx \frac{2\pi}{\lambda}\frac{y}{L_2}$$

where $(x, y)$ are detector plane coordinates relative to the beam center and $L_2$ is the sample-to-detector distance.

---

### 1.2 Transmission Correction
The neutron transmission ratio $T(\lambda)$ as a function of wavelength is:

$$T(\lambda) = \frac{I_{\text{trans}}(\lambda)}{I_{\text{direct}}(\lambda)}$$

where:
- $I_{\text{trans}}(\lambda)$ is the beam intensity measured at the transmission monitor with the sample (or can) in the beam.
- $I_{\text{direct}}(\lambda)$ is the direct incident beam intensity measured with an empty beam.

In `sans_auto_reducer.reduction.strategies._setup_isis_session`:
- Sample transmission: `ici.TransmissionSample(sample_trans, sample_direct)`
- Can transmission: `ici.TransmissionCan(can_trans, can_direct)`

Mantid produces two transmission representations:
1. `_unfitted`: Raw measured transmission ratio $T(\lambda)$ per wavelength bin.
2. Fitted: Polynomial or spline fit smoothing out statistical noise across $\lambda$.

Both are saved as ASCII tables with columns:
`# Wavelength(A)    Transmission    Error`

---

### 1.3 Container (Can) & Background Subtraction
To extract the net macroscopic differential scattering cross-section $\frac{d\Sigma}{d\Omega}(Q)$ in absolute units ($\text{cm}^{-1}$):

$$I_{\text{sub}}(Q) = \left( \frac{I_{\text{sample}}(Q)}{M_{\text{sample}} \cdot T_{\text{sample}}(\lambda)} \right) - \left( \frac{I_{\text{can}}(Q)}{M_{\text{can}} \cdot T_{\text{can}}(\lambda)} \right)$$

where:
- $M$ is the incident beam monitor counts used for flux normalisation.
- $T_{\text{sample}}$ and $T_{\text{can}}$ are the respective transmissions.
- Absolute intensity scale factor is determined from instrument calibration files defined in the user mask TOML file (e.g. vanadium or direct beam calibration).

In addition to $I_{\text{sub}}(Q)$, `sans_auto_reducer` extracts and persists:
- $I_{\text{sample, unsub}}(Q)$: Unsubtracted sample scattering (`*_sample_unsubtracted.h5`).
- $I_{\text{can}}(Q)$: Standalone container scattering (`*_can.h5`).

---

### 1.4 Wavelength Overlap Strategy (Multiple Scattering Diagnostics)
The `WavelengthOverlapStrategy` partitions the incident polychromatic TOF spectrum into discrete wavelength sub-bands:
- Default slices: $[1.0, 4.0]\ \text{Å}$, $[4.0, 7.0]\ \text{Å}$, $[7.0, 10.0]\ \text{Å}$, $[10.0, 13.0]\ \text{Å}$.

**Physical Rationale:**
In the single scattering regime, the macroscopic cross-section $\frac{d\Sigma}{d\Omega}(Q)$ is an intrinsic material property independent of the probe wavelength $\lambda$. If curves from different wavelength bands diverge systematically at identical $Q$, this indicates:
1. Multiple scattering within the sample.
2. Inaccurate wavelength-dependent transmission corrections.
3. Inelastic scattering effects or gravity-induced beam droop on cold neutrons.

---

### 1.5 Anisotropic Sector Masking
The `AnisotropicSectorStrategy` reduces scattering within defined azimuthal detector sectors:
- Angular sector: $\phi \in [\phi_{\text{min}}, \phi_{\text{max}}]$ on the detector face.
- Mirror symmetry: $\phi \pm 180^\circ$ (via `use_mirror=True`).
- Default sectors: $[-30^\circ, 30^\circ]$ (horizontal axis) and $[60^\circ, 120^\circ]$ (vertical axis).

**Physical Rationale:**
Used for aligned systems (e.g. shear cells, magnetic fields, stretched polymers, flow birefringence) where scattering is non-centrosymmetric. Comparing orthogonal azimuthal averages reveals molecular or structural orientation.

---

### 1.6 Run Summing (`add_runs`)
Summing multiple short exposures improves count statistics for weakly scattering samples:
1. **Histogram Mode (`binning="Monitors"`):** Raw detector counts and monitor time channels are rebinned to match monitor spectra and accumulated into a single NeXus workspace.
2. **Event Mode (`saveAsEvent=True`):** Individual neutron event timestamps and pulse IDs are preserved and overlaid (`isOverlay=True`).
3. **Scientific Integrity Gate:** Before summing, NeXus metadata must prove the files represent identical physical states:
   - `sample_uuid`: Confirms identical chemical/physical sample container.
   - `measurement_uuid`: Confirms identical environmental/temperature run stage.

---

### 1.7 Synthetic / Mock Models
For testing in environments lacking Mantid, `Mock1DStrategy` synthesizes a generalized Guinier-Porod scattering function:

$$I(Q) = \frac{I_0}{\left(1 + \frac{Q^2 R_g^2}{3}\right)^2} + I_{\text{bg}}$$

with synthetic Gaussian uncertainty:

$$\sigma(Q) = \max\left(0.03 \cdot I(Q) + \frac{0.004}{\sqrt{Q}}, 0.002\right)$$

and synthetic transmission:

$$T(\lambda) = 0.65 \cdot \exp(-0.04 \lambda) + \epsilon, \quad \epsilon \sim \mathcal{N}(0, 0.005)$$

---

## 2. Scientific Assumptions and Physical Validity

| Assumption | Physical Context | Validity Boundary | Risk / Consequence if Violated |
|---|---|---|---|
| Single Scattering Approximation | Basic SANS reduction models assume each detected neutron scattered exactly once. | Sample transmission $T \gtrsim 0.85$ (85%). | If $T < 0.70$, multiple scattering distorts apparent particle size and smearing $I(Q)$. |
| Uniform Flat Cell Geometry | Transmission correction assumes sample geometry is planar and perpendicular to beam. | Standard ISIS quartz cuvettes (1mm, 2mm). | Curved capillaries or tilted cells produce non-uniform transmission across detector angles. |
| Isotropic Azimuthal Averaging | 1D azimuthal integration averages over $2\pi$ radians around beam center. | Isotropic fluids, unaligned polymers, powders. | In anisotropic samples (flow, shear, magnetic alignment), standard 1D averaging obliterates directional physics. |
| Poisson Counting Uncertainty | Mantid propagates errors using standard Gaussian error propagation: $\sigma_I^2 = \sum (\partial I / \partial x_i)^2 \sigma_{x_i}^2$. | High counts per bin ($N > 20$). | In low-count high-$Q$ regions or strongly absorbing samples, Gaussian assumptions underestimate true Poisson confidence intervals. |
| Run Adder Metadata Parity | `add_runs` checks `sample_uuid` and `measurement_uuid`. | Dependent on beamline data acquisition system writing valid UUIDs. | If DAQ fails to log UUIDs, run adder will refuse valid runs unless check is disabled. |

---

## 3. Scientific Validation Gaps & Reproducibility Deficiencies

1. **Absence of Calibrated Reference Fixtures (CRITICAL SCIENTIFIC RISK):**
   - The repository contains **no** curated experimental reference NeXus raw datasets or validated reduced outputs (e.g. glassy carbon or porous silica reference standards).
   - Automated tests only test `Mock1DStrategy` or monkeypatched functions. The actual Mantid reduction routines (`Standard1DStrategy`, `Reduction2DQStrategy`) are never executed or numerically verified in the automated test suite.
2. **Missing Reduction Provenance in Saved Data:**
   - While `save_1d_nxcansas` creates compliant NXcanSAS v1.1 groups, it does **not** record complete reduction provenance:
     - Missing: User mask file checksum/content.
     - Missing: Beam center coordinates $(x_0, y_0)$.
     - Missing: Detector distances and sample thickness.
     - Missing: Mantid algorithm version and execution history tree.
3. **Loop State Reset in Anisotropic Sector Reductions:**
   - In `reduction/strategies.py:716-724`, the loop over sectors re-invokes `_setup_isis_session`, which calls `ici.Clean()` each iteration. This reloads the sample file from disk for each sector rather than retaining the workspace in memory and varying only `ici.SetPhiLimit()`, introducing performance overhead and relying on disk caching.
4. **Fallback Uncorrected Sample/Can Divergence:**
   - In `_save_unsubtracted_and_can` (lines 405-475), if Mantid lacks `save_can=True` support, the code initiates secondary standalone reductions for sample-only and can-only. However, the standalone can reduction is invoked with `sample_run=request.can_run` and `sample_trans=can_trans`, which may apply sample normalisation settings rather than pure empty cell correction.
