import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { feature } from 'topojson-client'
import landTopology from 'world-atlas/land-110m.json'
import type { EventSummary, Station } from '../lib/types'

export type EarthMode = 'all' | 'real' | 'synthetic'

interface Earth3DProps {
  events: EventSummary[]
  stations: Station[]
  mode: EarthMode
  onSelectEvent: (event: EventSummary | null) => void
  selectedEventId: number | null
  autoRotate: boolean
}

const EARTH_RADIUS = 5

export function latLonToVector3(latitude: number, longitude: number, radius = EARTH_RADIUS): THREE.Vector3 {
  const phi = ((90 - latitude) * Math.PI) / 180
  const theta = ((longitude + 180) * Math.PI) / 180
  return new THREE.Vector3(
    -radius * Math.sin(phi) * Math.cos(theta),
    radius * Math.cos(phi),
    radius * Math.sin(phi) * Math.sin(theta),
  )
}

export function buildEarthTexture(): THREE.CanvasTexture {
  const width = 2048
  const height = 1024
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d')
  if (!context) return new THREE.CanvasTexture(canvas)

  const ocean = context.createLinearGradient(0, 0, 0, height)
  ocean.addColorStop(0, '#071523')
  ocean.addColorStop(0.5, '#0a1c2d')
  ocean.addColorStop(1, '#061321')
  context.fillStyle = ocean
  context.fillRect(0, 0, width, height)

  // Graticule
  context.strokeStyle = 'rgba(56, 189, 248, 0.11)'
  context.lineWidth = 1
  for (let longitude = -180; longitude <= 180; longitude += 15) {
    const x = ((longitude + 180) / 360) * width
    context.beginPath()
    context.moveTo(x, 0)
    context.lineTo(x, height)
    context.stroke()
  }
  for (let latitude = -75; latitude <= 75; latitude += 15) {
    const y = ((90 - latitude) / 180) * height
    context.beginPath()
    context.moveTo(0, y)
    context.lineTo(width, y)
    context.stroke()
  }
  context.strokeStyle = 'rgba(56, 189, 248, 0.22)'
  const equatorY = height / 2
  context.beginPath()
  context.moveTo(0, equatorY)
  context.lineTo(width, equatorY)
  context.stroke()

  // Land polygons from the bundled world-atlas dataset.
  const land = feature(landTopology as never, (landTopology as { objects: { land: unknown } }).objects.land as never) as unknown as {
    type: string
    features?: { geometry: { type: string; coordinates: number[][][] | number[][][][] } }[]
    geometry?: { type: string; coordinates: number[][][] | number[][][][] }
  }

  const polygons: number[][][][] = []
  const collect = (geometry: { type: string; coordinates: number[][][] | number[][][][] }) => {
    if (geometry.type === 'Polygon') polygons.push(geometry.coordinates as number[][][])
    if (geometry.type === 'MultiPolygon') polygons.push(...(geometry.coordinates as number[][][][]))
  }
  if (land.type === 'FeatureCollection' && land.features) land.features.forEach((item) => collect(item.geometry))
  else if (land.geometry) collect(land.geometry)

  const project = (longitude: number, latitude: number): [number, number] => [
    ((longitude + 180) / 360) * width,
    ((90 - latitude) / 180) * height,
  ]

  polygons.forEach((polygon) => {
    context.beginPath()
    polygon.forEach((ring) => {
      ring.forEach(([longitude, latitude], index) => {
        const [x, y] = project(longitude, latitude)
        if (index === 0) context.moveTo(x, y)
        else context.lineTo(x, y)
      })
      context.closePath()
    })
    const landGradient = context.createLinearGradient(0, 0, 0, height)
    landGradient.addColorStop(0, '#17313f')
    landGradient.addColorStop(0.45, '#1b3c45')
    landGradient.addColorStop(0.7, '#18323a')
    landGradient.addColorStop(1, '#122a34')
    context.fillStyle = landGradient
    context.fill()
    context.strokeStyle = 'rgba(94, 234, 212, 0.24)'
    context.lineWidth = 1.1
    context.stroke()
  })

  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.anisotropy = 4
  return texture
}

export function buildStars(): THREE.Points {
  const count = 1800
  const positions = new Float32Array(count * 3)
  const random = (seed: number) => {
    let value = seed
    return () => {
      value = (value * 16807) % 2147483647
      return (value - 1) / 2147483646
    }
  }
  const next = random(91)
  for (let index = 0; index < count; index += 1) {
    const radius = 26 + next() * 34
    const theta = next() * Math.PI * 2
    const phi = Math.acos(2 * next() - 1)
    positions[index * 3] = radius * Math.sin(phi) * Math.cos(theta)
    positions[index * 3 + 1] = radius * Math.cos(phi)
    positions[index * 3 + 2] = radius * Math.sin(phi) * Math.sin(theta)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  return new THREE.Points(
    geometry,
    new THREE.PointsMaterial({ color: 0x93c5fd, size: 0.09, transparent: true, opacity: 0.7, sizeAttenuation: true }),
  )
}

export function Earth3D({ events, stations, mode, onSelectEvent, selectedEventId, autoRotate }: Earth3DProps) {
  const mountRef = useRef<HTMLDivElement>(null)
  const [ready, setReady] = useState(false)
  const sceneRef = useRef<{
    renderer: THREE.WebGLRenderer
    scene: THREE.Scene
    camera: THREE.PerspectiveCamera
    controls: OrbitControls
    markerGroup: THREE.Group
    globeGroup: THREE.Group
    eventMeshes: Map<number, THREE.Mesh>
    dispose: () => void
  } | null>(null)
  const onSelectRef = useRef(onSelectEvent)
  onSelectRef.current = onSelectEvent
  const selectedRef = useRef(selectedEventId)
  selectedRef.current = selectedEventId

  const filtered = useMemo(
    () => events.filter((event) => (mode === 'all' ? true : mode === 'real' ? !event.is_synthetic : event.is_synthetic)),
    [events, mode],
  )

  useEffect(() => {
    const mount = mountRef.current
    if (!mount) return
    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(42, mount.clientWidth / Math.max(1, mount.clientHeight), 0.1, 200)
    camera.position.set(0, 3.2, 13.6)
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.setSize(mount.clientWidth, mount.clientHeight)
    renderer.setClearColor(0x03060c, 0)
    mount.appendChild(renderer.domElement)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.dampingFactor = 0.06
    controls.minDistance = 6.7
    controls.maxDistance = 24
    controls.rotateSpeed = 0.55
    controls.enablePan = false
    controls.autoRotateSpeed = 0.35

    scene.add(new THREE.AmbientLight(0x8ea9c9, 0.9))
    const keyLight = new THREE.DirectionalLight(0xc7f4ff, 2.2)
    keyLight.position.set(8, 6, 10)
    scene.add(keyLight)
    const rimLight = new THREE.DirectionalLight(0x7c3aed, 0.9)
    rimLight.position.set(-10, -4, -8)
    scene.add(rimLight)

    const stars = buildStars()
    scene.add(stars)

    const globeGroup = new THREE.Group()
    globeGroup.rotation.z = (23.5 * Math.PI) / 180
    scene.add(globeGroup)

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

    const glow = new THREE.Mesh(
      new THREE.SphereGeometry(EARTH_RADIUS * 1.22, 48, 32),
      new THREE.MeshBasicMaterial({ color: 0x0e7490, transparent: true, opacity: 0.035, side: THREE.BackSide, depthWrite: false }),
    )
    globeGroup.add(glow)

    const markerGroup = new THREE.Group()
    globeGroup.add(markerGroup)

    const eventMeshes = new Map<number, THREE.Mesh>()
    const dispose = () => {
      controls.dispose()
      renderer.dispose()
      scene.traverse((object) => {
        if (object instanceof THREE.Mesh || object instanceof THREE.Points) {
          object.geometry?.dispose()
          const material = object.material
          if (Array.isArray(material)) material.forEach((item) => item.dispose())
          else material?.dispose()
        }
      })
      if (renderer.domElement.parentElement === mount) mount.removeChild(renderer.domElement)
    }

    sceneRef.current = { renderer, scene, camera, controls, markerGroup, globeGroup, eventMeshes, dispose }
    setReady(true)

    const resize = () => {
      if (!mount) return
      camera.aspect = mount.clientWidth / Math.max(1, mount.clientHeight)
      camera.updateProjectionMatrix()
      renderer.setSize(mount.clientWidth, mount.clientHeight)
    }
    const observer = new ResizeObserver(resize)
    observer.observe(mount)

    const raycaster = new THREE.Raycaster()
    const pointer = new THREE.Vector2()
    let downX = 0
    let downY = 0
    const onPointerDown = (event: PointerEvent) => {
      downX = event.clientX
      downY = event.clientY
    }
    const onPointerUp = (event: PointerEvent) => {
      if (Math.hypot(event.clientX - downX, event.clientY - downY) > 5) return
      const rect = renderer.domElement.getBoundingClientRect()
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
      raycaster.setFromCamera(pointer, camera)
      const hits = raycaster.intersectObjects([...eventMeshes.values()], false)
      if (hits.length > 0) {
        const id = Number(hits[0].object.userData.eventId)
        const found = events.find((item) => item.id === id)
        if (found) onSelectRef.current(found)
      }
    }
    renderer.domElement.addEventListener('pointerdown', onPointerDown)
    renderer.domElement.addEventListener('pointerup', onPointerUp)

    let frame = 0
    let animationFrame = 0
    const animate = () => {
      animationFrame = requestAnimationFrame(animate)
      frame += 1
      controls.update()
      stars.rotation.y += 0.00012
      if (selectedRef.current !== null) {
        const mesh = eventMeshes.get(selectedRef.current)
        if (mesh) {
          const base = Number(mesh.userData.baseScale ?? 1)
          const pulse = base * (1.3 + Math.sin(frame * 0.08) * 0.35)
          mesh.scale.setScalar(pulse)
        }
      }
      renderer.render(scene, camera)
    }
    animate()

    return () => {
      observer.disconnect()
      cancelAnimationFrame(animationFrame)
      renderer.domElement.removeEventListener('pointerdown', onPointerDown)
      renderer.domElement.removeEventListener('pointerup', onPointerUp)
      dispose()
      sceneRef.current = null
      setReady(false)
    }
    // Scene is intentionally created once; markers are synchronized below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const context = sceneRef.current
    if (!context) return
    const { markerGroup, eventMeshes } = context
    while (markerGroup.children.length) {
      const child = markerGroup.children.pop()
      if (child instanceof THREE.Mesh) {
        child.geometry.dispose()
        if (Array.isArray(child.material)) child.material.forEach((item) => item.dispose())
        else child.material.dispose()
      }
    }
    eventMeshes.clear()

    filtered.forEach((event) => {
      if (event.latitude === null || event.longitude === null) return
      const position = latLonToVector3(event.latitude, event.longitude, EARTH_RADIUS + 0.035)
      const color = event.is_synthetic ? 0xfbbf24 : 0x34d399
      const marker = new THREE.Mesh(
        new THREE.SphereGeometry(0.065, 12, 12),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.98 }),
      )
      marker.position.copy(position)
      marker.userData.eventId = event.id
      marker.userData.baseScale = 1
      marker.scale.setScalar(selectedEventId === event.id ? 1.8 : 1)
      markerGroup.add(marker)
      eventMeshes.set(event.id, marker)

      const halo = new THREE.Mesh(
        new THREE.SphereGeometry(0.15, 10, 10),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.16, depthWrite: false }),
      )
      halo.position.copy(position)
      halo.userData.eventId = event.id
      markerGroup.add(halo)
    })

    stations.forEach((station) => {
      if (!Number.isFinite(station.latitude) || !Number.isFinite(station.longitude)) return
      const position = latLonToVector3(station.latitude, station.longitude, EARTH_RADIUS + 0.03)
      const marker = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.072),
        new THREE.MeshBasicMaterial({ color: station.is_synthetic ? 0xa78bfa : 0x60a5fa }),
      )
      marker.position.copy(position)
      markerGroup.add(marker)
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(0.1, 0.16, 24),
        new THREE.MeshBasicMaterial({ color: 0xa78bfa, side: THREE.DoubleSide, transparent: true, opacity: 0.38 }),
      )
      ring.position.copy(position)
      ring.lookAt(0, 0, 0)
      markerGroup.add(ring)
    })
  }, [filtered, stations, selectedEventId, ready])

  useEffect(() => {
    if (sceneRef.current) sceneRef.current.controls.autoRotate = autoRotate
  }, [autoRotate])

  const zoom = (direction: number) => {
    const context = sceneRef.current
    if (!context) return
    const offset = context.camera.position.clone().sub(context.controls.target)
    const distance = Math.max(6.8, Math.min(23, offset.length() * (direction > 0 ? 0.82 : 1.22)))
    offset.setLength(distance)
    context.camera.position.copy(context.controls.target.clone().add(offset))
  }

  const reset = () => {
    const context = sceneRef.current
    if (!context) return
    context.camera.position.set(0, 3.2, 13.6)
    context.controls.target.set(0, 0, 0)
    context.controls.update()
  }

  return (
    <div className="earth-wrap">
      <div ref={mountRef} className="earth-canvas" />
      {!ready && <div className="loading-block" style={{ position: 'absolute', inset: 0 }}>Initializing 3D globe…</div>}
      <div className="earth-controls">
        <button onClick={() => zoom(1)} title="Zoom in">+</button>
        <button onClick={() => zoom(-1)} title="Zoom out">−</button>
        <button onClick={reset} title="Reset view">⌂</button>
      </div>
    </div>
  )
}
