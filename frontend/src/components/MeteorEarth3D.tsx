import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { buildEarthTexture, buildStars, latLonToVector3 } from './Earth3D'
import type { SimulationResult } from '../lib/simulation'

interface MeteorEarth3DProps {
  result: SimulationResult | null
  showTrajectory?: boolean
  showRays?: boolean
  height?: number
}

const EARTH_RADIUS = 5
// Vertical exaggeration for the entry corridor. 100 km of real altitude is
// ~1.6% of the Earth radius, which would be invisible at this scale.
const ALTITUDE_EXAGGERATION = 42

function surfacePoint(latitude: number, longitude: number): THREE.Vector3 {
  return latLonToVector3(latitude, longitude, EARTH_RADIUS * 1.002)
}

function altitudePoint(latitude: number, longitude: number, altitudeKm: number): THREE.Vector3 {
  const scaled = Math.max(0, altitudeKm) / ALTITUDE_EXAGGERATION
  return latLonToVector3(latitude, longitude, EARTH_RADIUS + scaled)
}

function tangentRing(latitude: number, longitude: number, radiusKm: number, color: number, opacity: number): THREE.Mesh {
  const angular = Math.min(0.9, radiusKm / 6371.0088)
  const geometry = new THREE.RingGeometry(EARTH_RADIUS * 0.997, EARTH_RADIUS * 1.002, 96, 1, 0, Math.PI * 2)
  const mesh = new THREE.Mesh(
    geometry,
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity, side: THREE.DoubleSide, depthWrite: false }),
  )
  // Scale the ring to the requested ground radius, then orient it tangent to
  // the sphere at the estimate location.
  const scale = Math.max(0.0015, angular)
  mesh.scale.set(scale, scale, scale)
  const normal = surfacePoint(latitude, longitude).normalize()
  mesh.position.copy(normal.clone().multiplyScalar(EARTH_RADIUS * 0.999))
  mesh.lookAt(normal.clone().multiplyScalar(EARTH_RADIUS * 2))
  return mesh
}

export function MeteorEarth3D({ result, showTrajectory = true, showRays = true, height = 440 }: MeteorEarth3DProps) {
  const mountRef = useRef<HTMLDivElement>(null)
  const contentRef = useRef<THREE.Group | null>(null)
  const globeRef = useRef<THREE.Group | null>(null)
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null)
  const [ready, setReady] = useState(false)
  const [webglError, setWebglError] = useState<string | null>(null)

  useEffect(() => {
    const mount = mountRef.current
    if (!mount) return
    let renderer: THREE.WebGLRenderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' })
    } catch (error) {
      setWebglError(String(error))
      return
    }
    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(42, mount.clientWidth / Math.max(1, mount.clientHeight), 0.1, 200)
    camera.position.set(0, 3.2, 13.6)
    cameraRef.current = camera
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.setSize(mount.clientWidth, mount.clientHeight)
    renderer.setClearColor(0x03060c, 0)
    mount.appendChild(renderer.domElement)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.dampingFactor = 0.06
    controls.minDistance = 6.7
    controls.maxDistance = 26
    controls.rotateSpeed = 0.55
    controls.enablePan = false

    scene.add(new THREE.AmbientLight(0x8ea9c9, 1.05))
    const keyLight = new THREE.DirectionalLight(0xc7f4ff, 2.2)
    keyLight.position.set(8, 6, 10)
    scene.add(keyLight)
    const rimLight = new THREE.DirectionalLight(0x7c3aed, 0.9)
    rimLight.position.set(-10, -4, -8)
    scene.add(rimLight)
    scene.add(buildStars())

    const globeGroup = new THREE.Group()
    globeGroup.rotation.z = (23.5 * Math.PI) / 180
    scene.add(globeGroup)
    globeRef.current = globeGroup

    const earth = new THREE.Mesh(
      new THREE.SphereGeometry(EARTH_RADIUS, 96, 64),
      new THREE.MeshStandardMaterial({ map: buildEarthTexture(), roughness: 0.92, metalness: 0.06 }),
    )
    globeGroup.add(earth)
    const atmosphere = new THREE.Mesh(
      new THREE.SphereGeometry(EARTH_RADIUS * 1.085, 64, 48),
      new THREE.MeshBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.085, side: THREE.BackSide, depthWrite: false }),
    )
    globeGroup.add(atmosphere)

    const content = new THREE.Group()
    globeGroup.add(content)
    contentRef.current = content
    setReady(true)

    const resize = () => {
      camera.aspect = mount.clientWidth / Math.max(1, mount.clientHeight)
      camera.updateProjectionMatrix()
      renderer.setSize(mount.clientWidth, mount.clientHeight)
    }
    const observer = new ResizeObserver(resize)
    observer.observe(mount)

    let frame = 0
    const animate = () => {
      frame = requestAnimationFrame(animate)
      controls.update()
      renderer.render(scene, camera)
    }
    animate()

    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      controls.dispose()
      renderer.dispose()
      scene.traverse((object) => {
        if (object instanceof THREE.Mesh || object instanceof THREE.Points || object instanceof THREE.Line) {
          object.geometry?.dispose()
          const material = object.material
          if (Array.isArray(material)) material.forEach((item) => item.dispose())
          else material?.dispose()
        }
      })
      if (renderer.domElement.parentElement === mount) mount.removeChild(renderer.domElement)
      contentRef.current = null
      globeRef.current = null
    }
  }, [])

  useEffect(() => {
    const content = contentRef.current
    const globe = globeRef.current
    if (!ready || !content || !globe || !result) return
    while (content.children.length) {
      const child = content.children.pop()
      if (child instanceof THREE.Mesh || child instanceof THREE.Line) {
        child.geometry.dispose()
        const material = child.material
        if (Array.isArray(material)) material.forEach((item) => item.dispose())
        else material.dispose()
      }
    }

    const truth = result.ground_truth
    const truthIsGround = truth.event_type !== 'airburst'
    const truthLat = truth.latitude
    const truthLon = truth.longitude
    const isBackground = result.scenario.type === 'background'

    if (!isBackground) {
      // Entry trajectory from the simulated samples (not a drawing).
      const trajectory = result.entry?.trajectory ?? []
      if (showTrajectory && trajectory.length > 1) {
        const points = trajectory.map((sample) =>
          altitudePoint(sample.latitude, sample.longitude, sample.altitude_km),
        )
        const geometry = new THREE.BufferGeometry().setFromPoints(points)
        content.add(
          new THREE.Line(
            geometry,
            new THREE.LineBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.85 }),
          ),
        )
        const start = points[0]
        const startMarker = new THREE.Mesh(
          new THREE.SphereGeometry(0.055, 14, 10),
          new THREE.MeshBasicMaterial({ color: 0xfbbf24 }),
        )
        startMarker.position.copy(start)
        content.add(startMarker)
      }

      // Ground truth: ground-impact point or airburst point.
      const truthPoint = truthIsGround
        ? surfacePoint(truthLat, truthLon)
        : altitudePoint(truthLat, truthLon, truth.altitude_km ?? 0)
      const truthMarker = new THREE.Mesh(
        new THREE.SphereGeometry(0.085, 18, 12),
        new THREE.MeshBasicMaterial({ color: 0xf97316 }),
      )
      truthMarker.position.copy(truthPoint)
      content.add(truthMarker)

      // Independent estimate and its 95% horizontal uncertainty ring.
      const localization = result.localization
      const estimate = localization.status === 'estimated' ? localization.estimate : null
      if (estimate) {
        const estimatePoint = surfacePoint(estimate.latitude, estimate.longitude)
        const estimateMarker = new THREE.Mesh(
          new THREE.SphereGeometry(0.07, 18, 12),
          new THREE.MeshBasicMaterial({ color: 0x22d3ee }),
        )
        estimateMarker.position.copy(estimatePoint)
        content.add(estimateMarker)

        const radiusKm = localization.uncertainty?.horizontal_95pct_km ?? 0
        if (radiusKm > 0) {
          content.add(tangentRing(estimate.latitude, estimate.longitude, radiusKm, 0x22d3ee, 0.42))
        }
        // Dotted connector between estimate and truth (error line).
        const connector = new THREE.BufferGeometry().setFromPoints([estimatePoint, truthPoint])
        content.add(
          new THREE.Line(
            connector,
            new THREE.LineDashedMaterial({ color: 0x94a3b8, dashSize: 0.16, gapSize: 0.1, transparent: true, opacity: 0.8 }),
          ),
        )
      }

      // Virtual station network, coloured by whether the channel detected.
      const detections = new Map<string, boolean>()
      for (const station of result.infrasound.stations) detections.set(station.station_code, Boolean(station.detected))
      for (const station of result.seismic.stations) {
        detections.set(station.station_code, detections.get(station.station_code) || Boolean(station.detected))
      }
      for (const station of result.network.stations) {
        const point = surfacePoint(station.latitude, station.longitude)
        const detected = detections.get(station.station_code) ?? false
        const marker = new THREE.Mesh(
          new THREE.SphereGeometry(detected ? 0.045 : 0.03, 10, 8),
          new THREE.MeshBasicMaterial({ color: detected ? 0x34d399 : 0x64748b }),
        )
        marker.position.copy(point)
        content.add(marker)

        if (showRays && detected && estimate && !isBackground) {
          const rayGeometry = new THREE.BufferGeometry().setFromPoints([
            surfacePoint(estimate.latitude, estimate.longitude),
            point,
          ])
          content.add(
            new THREE.Line(
              rayGeometry,
              new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.18 }),
            ),
          )
        }
      }
    } else {
      // Background scenario: stations still exist, no source geometry.
      for (const station of result.network.stations) {
        const marker = new THREE.Mesh(
          new THREE.SphereGeometry(0.03, 10, 8),
          new THREE.MeshBasicMaterial({ color: 0x64748b }),
        )
        marker.position.copy(surfacePoint(station.latitude, station.longitude))
        content.add(marker)
      }
    }

    // Centre the camera on the scenario region the first time a result loads.
    const focusLat = result.localization.estimate?.latitude ?? truth.latitude
    const focusLon = result.localization.estimate?.longitude ?? truth.longitude
    const activeCamera = cameraRef.current
    if (activeCamera && Number.isFinite(focusLat) && Number.isFinite(focusLon)) {
      const normal = surfacePoint(focusLat, focusLon).normalize()
      // Undo the globe's axial tilt so the camera looks at the correct point.
      normal.applyAxisAngle(new THREE.Vector3(0, 0, 1), -(23.5 * Math.PI) / 180)
      activeCamera.position.copy(normal.multiplyScalar(13.6))
      activeCamera.lookAt(0, 0, 0)
    }
  }, [result, ready, showTrajectory, showRays])

  return (
    <div className="meteor-earth-wrap" style={{ height }}>
      <div ref={mountRef} className="meteor-earth-canvas" />
      {webglError && <div className="meteor-earth-error">WebGL unavailable: {webglError}</div>}
      {!result && (
        <div className="meteor-earth-placeholder">
          <strong>No scenario loaded</strong>
          <span>Run a scenario or load one from history to see the trajectory, estimate and station network.</span>
        </div>
      )}
      {result && (
        <div className="meteor-earth-legend">
          <span><i className="dot dot-truth" /> Ground truth</span>
          <span><i className="dot dot-estimate" /> Estimate (95% ring)</span>
          <span><i className="dot dot-station" /> Station</span>
          <span><i className="dot dot-detected" /> Detecting station</span>
          <span className="legend-note">
            {result.scenario.type === 'meteor' ? 'Altitude exaggerated ×42' : 'Surface geometry'}
          </span>
        </div>
      )}
    </div>
  )
}
