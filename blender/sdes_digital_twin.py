"""
SDES Blender Digital Twin — Premium Futuristic Electric Scooter
================================================================
A production-quality Blender Python script that creates a detailed,
futuristic electric scooter model and animates it in real-time via ZeroMQ.

Inspired by: Concept EV scooter design with swept body, LED edge accents,
disc brakes, alloy wheels, carbon fiber deck, copper spring suspension,
and an integrated digital display.

Usage:
    1. Open Blender 3.6+ / 4.x
    2. Switch to Scripting workspace
    3. Open this file in the Text Editor
    4. Press Alt+P to run
    5. Scooter builds automatically
    6. Press N → SDES tab → "Connect SDES" for live telemetry

Animated properties:
    ─ Wheel rotation (RPM)         ─ Steering turn
    ─ Brake light emission         ─ LED strip glow intensity
    ─ Battery gauge LED color      ─ Suspension spring compression
    ─ Speed-based motion (forward travel + subtle vibration)

Author: SDES Project — Phase 6
"""

import bpy
import bmesh
import math
import time
import json
from mathutils import Vector, Matrix, Euler

# ZeroMQ (optional)
try:
    import zmq
    HAS_ZMQ = True
except ImportError:
    HAS_ZMQ = False
    print("[SDES] pyzmq not found → Demo mode.")

# =============================================================================
# Dimensions (meters, to-scale)
# =============================================================================

# Wheels
WHEEL_RADIUS     = 0.125       # 10″ wheel
WHEEL_WIDTH      = 0.055
TYRE_SECTION     = 0.030       # tyre cross-section radius
HUB_RADIUS       = 0.040
HUB_INNER        = 0.025
SPOKE_COUNT      = 5           # alloy spoke arms

# Disc brake
DISC_RADIUS      = 0.095
DISC_THICKNESS   = 0.003
CALIPER_SIZE     = 0.035

# Body
WHEELBASE        = 0.65        # axle-to-axle
DECK_LENGTH      = 0.50
DECK_WIDTH       = 0.17
DECK_THICK       = 0.022
DECK_HEIGHT      = 0.15        # ground clearance

# Stem / head tube
STEM_HEIGHT      = 0.82
STEM_TILT        = 14          # degrees forward

# Fork
FORK_OFFSET      = 0.04        # left-right from center
FORK_UPPER       = 0.30        # upper tube length
FORK_LOWER       = 0.28        # lower tube (slider)

# Fender
FENDER_COVERAGE  = 100         # degrees of wheel covered

# Handlebar
HBAR_WIDTH       = 0.48
GRIP_LENGTH      = 0.11
GRIP_RADIUS      = 0.016

# Suspension spring
SPRING_COILS     = 6
SPRING_RADIUS    = 0.012
SPRING_WIRE      = 0.003

# Body shell (the big curved piece connecting stem to rear)
SHELL_THICKNESS  = 0.008

# LED strip
LED_WIDTH        = 0.004
LED_DEPTH        = 0.002

# ZeroMQ
ZMQ_HOST    = "localhost"
ZMQ_PORT    = 5556

# =============================================================================
# Color Palette — Futuristic Matte Gunmetal + Cyan Accents
# =============================================================================

C_BODY      = (0.10, 0.11, 0.13, 1.0)     # dark gunmetal
C_BODY_DARK = (0.04, 0.04, 0.05, 1.0)     # near-black panels
C_CARBON    = (0.06, 0.06, 0.07, 1.0)     # carbon fiber deck
C_ALLOY     = (0.55, 0.55, 0.58, 1.0)     # alloy silver
C_TYRE      = (0.025, 0.025, 0.03, 1.0)   # rubber
C_COPPER    = (0.72, 0.45, 0.20, 1.0)     # copper springs
C_DISC      = (0.40, 0.40, 0.42, 1.0)     # brake disc
C_CALIPER   = (0.18, 0.18, 0.20, 1.0)     # dark caliper
C_GRIP      = (0.08, 0.08, 0.09, 1.0)     # soft rubber grip
C_SCREEN_BG = (0.01, 0.01, 0.015, 1.0)    # display background

C_LED_CYAN   = (0.0, 0.85, 1.0, 1.0)       # accent LED
C_LED_WHITE  = (0.95, 0.98, 1.0, 1.0)      # headlight
C_BRAKE_OFF  = (0.25, 0.02, 0.02, 1.0)
C_BRAKE_ON   = (1.0, 0.05, 0.02, 1.0)

C_BATT_GREEN  = (0.1, 0.9, 0.4, 1.0)
C_BATT_YELLOW = (0.95, 0.8, 0.1, 1.0)
C_BATT_RED    = (0.95, 0.15, 0.1, 1.0)


# =============================================================================
# Material Factory
# =============================================================================

_mat_cache = {}

def mat(name, color, metallic=0.0, roughness=0.5, emission=0.0,
        clearcoat=0.0, specular=0.5):
    """Create or retrieve a PBR material."""
    if name in _mat_cache:
        return _mat_cache[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if hasattr(bsdf.inputs, "Coat Weight"):       # Blender 4.x
        bsdf.inputs["Coat Weight"].default_value = clearcoat
    elif "Clearcoat" in bsdf.inputs:               # Blender 3.x
        bsdf.inputs["Clearcoat"].default_value = clearcoat
    bsdf.inputs["Specular IOR Level" if "Specular IOR Level" in bsdf.inputs else "Specular"].default_value = specular
    if emission > 0:
        bsdf.inputs["Emission Color"].default_value = color
        bsdf.inputs["Emission Strength"].default_value = emission
    _mat_cache[name] = m
    return m


def set_mat(obj, material):
    if obj.data.materials:
        obj.data.materials[0] = material
    else:
        obj.data.materials.append(material)


def set_smooth(obj):
    """Enable smooth shading."""
    if hasattr(obj.data, 'shade_smooth'):
        obj.data.shade_smooth()
    else:
        for p in obj.data.polygons:
            p.use_smooth = True


# =============================================================================
# Geometry Helpers
# =============================================================================

def add_subsurf(obj, levels=2, render_levels=3):
    """Add subdivision surface modifier."""
    mod = obj.modifiers.new("Subsurf", 'SUBSURF')
    mod.levels = levels
    mod.render_levels = render_levels
    return mod


def add_bevel(obj, width=0.002, segments=3):
    """Add bevel modifier for edge softening."""
    mod = obj.modifiers.new("Bevel", 'BEVEL')
    mod.width = width
    mod.segments = segments
    return mod


def make_tube(name, points, radius=0.015, bevel_depth=None, material=None,
              resolution_u=12):
    """Create a tube along a path using bezier curve + bevel."""
    curve_data = bpy.data.curves.new(name, type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.resolution_u = resolution_u

    spline = curve_data.splines.new('BEZIER')
    spline.bezier_points.add(len(points) - 1)

    for i, pt in enumerate(points):
        bp = spline.bezier_points[i]
        bp.co = Vector(pt)
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'

    if bevel_depth is None:
        bevel_depth = radius
    curve_data.bevel_depth = bevel_depth
    curve_data.bevel_resolution = 8
    curve_data.fill_mode = 'FULL'
    curve_data.use_fill_caps = True

    obj = bpy.data.objects.new(name, curve_data)
    bpy.context.collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    return obj


def make_spring(name, center, axis, length, coils, radius, wire_r, material):
    """Create a coil spring using a helix curve."""
    curve_data = bpy.data.curves.new(name, type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.resolution_u = 8
    curve_data.bevel_depth = wire_r
    curve_data.bevel_resolution = 4
    curve_data.fill_mode = 'FULL'

    spline = curve_data.splines.new('POLY')
    n_pts = coils * 24
    spline.points.add(n_pts - 1)

    for i in range(n_pts):
        t = i / n_pts
        angle = t * coils * 2 * math.pi
        x = radius * math.cos(angle)
        y = radius * math.sin(angle)
        z = t * length
        spline.points[i].co = (x, y, z, 1)

    obj = bpy.data.objects.new(name, curve_data)
    bpy.context.collection.objects.link(obj)
    obj.location = Vector(center)
    if material:
        obj.data.materials.append(material)

    # Align to axis
    if axis == 'Z':
        pass  # default
    elif axis == 'Y':
        obj.rotation_euler = (math.pi / 2, 0, 0)

    return obj


# =============================================================================
# Wheel Builder
# =============================================================================

def build_wheel(name_prefix, location, material_tyre, material_alloy,
                material_disc, material_caliper, material_hub):
    """Build a detailed wheel: tyre, alloy spokes, hub, disc brake, caliper."""
    x, y, z = location
    parts = {}

    # --- Tyre (torus) ---
    bpy.ops.mesh.primitive_torus_add(
        major_radius=WHEEL_RADIUS,
        minor_radius=TYRE_SECTION,
        major_segments=64,
        minor_segments=24,
        location=(x, y, z),
        rotation=(math.pi / 2, 0, 0),
    )
    tyre = bpy.context.active_object
    tyre.name = f"{name_prefix}_Tyre"
    set_mat(tyre, material_tyre)
    set_smooth(tyre)
    parts['tyre'] = tyre

    # --- Rim (torus, slightly smaller) ---
    rim_r = WHEEL_RADIUS - TYRE_SECTION * 0.6
    bpy.ops.mesh.primitive_torus_add(
        major_radius=rim_r,
        minor_radius=0.010,
        major_segments=64,
        minor_segments=12,
        location=(x, y, z),
        rotation=(math.pi / 2, 0, 0),
    )
    rim = bpy.context.active_object
    rim.name = f"{name_prefix}_Rim"
    set_mat(rim, material_alloy)
    set_smooth(rim)
    parts['rim'] = rim

    # --- Hub (cylinder) ---
    bpy.ops.mesh.primitive_cylinder_add(
        radius=HUB_RADIUS,
        depth=WHEEL_WIDTH * 0.8,
        location=(x, y, z),
        rotation=(math.pi / 2, 0, 0),
        vertices=32,
    )
    hub = bpy.context.active_object
    hub.name = f"{name_prefix}_Hub"
    set_mat(hub, material_hub)
    set_smooth(hub)
    add_bevel(hub, 0.003, 2)
    parts['hub'] = hub

    # --- Alloy Spokes (5 arms, Y-shape) ---
    spoke_mat = material_alloy
    spoke_inner = HUB_RADIUS + 0.005
    spoke_outer = rim_r - 0.008

    for i in range(SPOKE_COUNT):
        angle = (2 * math.pi * i) / SPOKE_COUNT
        # Main spoke arm
        cx = math.cos(angle) * (spoke_inner + spoke_outer) / 2
        cz_off = math.sin(angle) * (spoke_inner + spoke_outer) / 2
        spoke_len = spoke_outer - spoke_inner

        bpy.ops.mesh.primitive_cube_add(
            size=1,
            location=(x + cx, y, z + cz_off),
        )
        spoke = bpy.context.active_object
        spoke.scale = (0.012, 0.006, spoke_len / 2)
        spoke.rotation_euler = (0, angle + math.pi / 2, 0)
        spoke.name = f"{name_prefix}_Spoke_{i}"
        set_mat(spoke, spoke_mat)
        set_smooth(spoke)
        add_bevel(spoke, 0.002, 2)
        parts[f'spoke_{i}'] = spoke

        # Y-split at outer end
        for side in [-1, 1]:
            split_angle = angle + side * 0.25
            sx = math.cos(split_angle) * spoke_outer * 0.85
            sz = math.sin(split_angle) * spoke_outer * 0.85
            ex = math.cos(split_angle) * spoke_outer
            ez = math.sin(split_angle) * spoke_outer
            mx = (sx + ex) / 2
            mz = (sz + ez) / 2
            s_len = math.sqrt((ex - sx) ** 2 + (ez - sz) ** 2)

            bpy.ops.mesh.primitive_cube_add(size=1, location=(x + mx, y, z + mz))
            ys = bpy.context.active_object
            ys.scale = (0.006, 0.005, s_len / 2)
            ys.rotation_euler = (0, split_angle + math.pi / 2, 0)
            ys.name = f"{name_prefix}_YSpoke_{i}_{side}"
            set_mat(ys, spoke_mat)
            set_smooth(ys)

    # --- Disc Brake ---
    dy_disc = y + WHEEL_WIDTH * 0.35
    bpy.ops.mesh.primitive_cylinder_add(
        radius=DISC_RADIUS,
        depth=DISC_THICKNESS,
        location=(x, dy_disc, z),
        rotation=(math.pi / 2, 0, 0),
        vertices=48,
    )
    disc = bpy.context.active_object
    disc.name = f"{name_prefix}_Disc"
    set_mat(disc, material_disc)
    set_smooth(disc)
    parts['disc'] = disc

    # Disc ventilation holes (boolean effect via small cylinders)
    for i in range(12):
        angle = (2 * math.pi * i) / 12
        hx = math.cos(angle) * DISC_RADIUS * 0.65
        hz = math.sin(angle) * DISC_RADIUS * 0.65
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.006,
            depth=DISC_THICKNESS * 3,
            location=(x + hx, dy_disc, z + hz),
            rotation=(math.pi / 2, 0, 0),
            vertices=8,
        )
        hole = bpy.context.active_object
        hole.name = f"{name_prefix}_DiscHole_{i}"
        set_mat(hole, mat("DiscHole", (0, 0, 0, 1)))

    # --- Brake Caliper ---
    bpy.ops.mesh.primitive_cube_add(
        size=1,
        location=(x - DISC_RADIUS * 0.75, dy_disc + 0.012, z + 0.01),
    )
    caliper = bpy.context.active_object
    caliper.scale = (CALIPER_SIZE / 2, 0.012, CALIPER_SIZE * 0.6 / 2)
    caliper.name = f"{name_prefix}_Caliper"
    set_mat(caliper, material_caliper)
    set_smooth(caliper)
    add_bevel(caliper, 0.004, 3)
    parts['caliper'] = caliper

    return parts


# =============================================================================
# Body Shell Builder (Refined)
# =============================================================================

def create_profile_curve(name, width, height, radius=0.01):
    """Create a rectangular curve profile with rounded corners for beveling."""
    if name in bpy.data.curves:
        return bpy.data.objects[name]
    
    bpy.ops.curve.primitive_bezier_circle_add(radius=1, location=(0,0,0))
    obj = bpy.context.active_object
    obj.name = name
    # Move to hidden layer or out of view
    obj.location = (0, 0, -50) 
    
    # Shape into rect
    # Bezier circle has 4 points. distinct handles.
    # Scaled to width/height
    obj.scale = (width/2, height/2, 1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj

def build_body_shell():
    """Build the main body shell — the curved piece from stem down to rear.
    Uses a bezier curve with a custom bevel object for a futuristic monocoque shape."""

    m_body = mat("Body", C_BODY, metallic=0.7, roughness=0.25, clearcoat=0.8)
    m_dark = mat("BodyDark", C_BODY_DARK, metallic=0.5, roughness=0.35)
    m_led = mat("LED_Cyan", C_LED_CYAN, emission=6.0)
    m_led_white = mat("LED_White", C_LED_WHITE, emission=8.0)
    m_carbon = mat("Carbon", C_CARBON, metallic=0.1, roughness=0.6)
    m_screen = mat("Screen", C_SCREEN_BG, emission=3.0)
    m_copper = mat("Copper", C_COPPER, metallic=0.9, roughness=0.3)
    m_brake = mat("BrakeLight", C_BRAKE_OFF, emission=0.0)
    m_grip = mat("Grip", C_GRIP, roughness=0.9)

    parts = {}

    # ── Custom Profiles ──
    # Main body profile (flattened oval)
    prof_body = create_profile_curve("Profile_Body", 0.12, 0.08)
    # Stem profile (tapered)
    prof_stem = create_profile_curve("Profile_Stem", 0.06, 0.08)

    # ── Stem / Head Tube ──
    tilt = math.radians(STEM_TILT)
    stem_base = (0, WHEELBASE - 0.05, DECK_HEIGHT + 0.01)
    stem_mid1 = (0, WHEELBASE - 0.02, DECK_HEIGHT + STEM_HEIGHT * 0.35)
    stem_mid2 = (0, WHEELBASE + 0.02, DECK_HEIGHT + STEM_HEIGHT * 0.7)
    stem_top = (0, WHEELBASE + math.sin(tilt) * 0.12,
                DECK_HEIGHT + STEM_HEIGHT)

    # Create curve
    stem_pts = [stem_base, stem_mid1, stem_mid2, stem_top]
    stem = make_tube("Stem", stem_pts, radius=1.0, material=m_body, resolution_u=24)
    # Apply custom bevel
    stem.data.bevel_mode = 'OBJECT'
    stem.data.bevel_object = prof_stem
    stem.data.use_fill_caps = True
    parts['stem'] = stem

    # ── Body Shell (Main Chassis) ──
    # Profile: curves down from stem, runs flat along deck, curves up at rear
    shell_pts = [
        (0, WHEELBASE - 0.05, DECK_HEIGHT + STEM_HEIGHT * 0.35),  # Upper stem connection
        (0, WHEELBASE - 0.15, DECK_HEIGHT + 0.15),                 # Throat
        (0, WHEELBASE * 0.5, DECK_HEIGHT + 0.05),                  # Mid-deck (lowest)
        (0, 0.15, DECK_HEIGHT + 0.06),                             # Rear rise
        (0, -0.05, DECK_HEIGHT + 0.12),                            # Rear tail
    ]
    shell = make_tube("BodyShell", shell_pts, radius=1.0, material=m_body, resolution_u=32)
    shell.data.bevel_mode = 'OBJECT'
    shell.data.bevel_object = prof_body
    shell.data.use_fill_caps = True
    parts['shell'] = shell

    # ── Side Panels (Integrated) ──
    # Instead of floating cubes, we make these plates attached to the shell
    for side_x in [-0.062, 0.062]:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(side_x, WHEELBASE * 0.45, DECK_HEIGHT + 0.07))
        panel = bpy.context.active_object
        panel.scale = (0.005, 0.25, 0.05)
        panel.name = f"SidePanel_{'L' if side_x < 0 else 'R'}"
        set_mat(panel, m_dark)
        set_smooth(panel)
        # Tilt to match body line
        panel.rotation_euler = (0, math.radians(-5), 0)
        parts[panel.name] = panel

        # ── LED Edge Strips (Housed in the panel gap) ──
        led_pts = [
            (side_x * 1.05, WHEELBASE - 0.15, DECK_HEIGHT + 0.16),
            (side_x * 1.05, WHEELBASE * 0.5, DECK_HEIGHT + 0.06),
            (side_x * 1.05, 0.10, DECK_HEIGHT + 0.08),
        ]
        led = make_tube(f"LEDStrip_{'L' if side_x < 0 else 'R'}",
                        led_pts, radius=0.003, material=m_led, resolution_u=16)
        parts[led.name] = led

    # ── Deck / Footboard (Integrated) ──
    # Sit nicely on top of the shell mid-section
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, WHEELBASE * 0.4, DECK_HEIGHT + 0.055))
    deck = bpy.context.active_object
    deck.scale = (DECK_WIDTH / 2, DECK_LENGTH / 2, 0.005)
    deck.name = "Deck"
    set_mat(deck, m_carbon)
    set_smooth(deck)
    add_bevel(deck, 0.01, 3)
    parts['deck'] = deck

    # Grip strips
    for i in range(8):
        offset_y = WHEELBASE * 0.25 + i * 0.035
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, offset_y, DECK_HEIGHT + 0.061))
        grip_strip = bpy.context.active_object
        grip_strip.scale = (DECK_WIDTH / 2 - 0.02, 0.008, 0.001)
        grip_strip.name = f"DeckGrip_{i}"
        set_mat(grip_strip, mat("DeckGripLine", (0.03, 0.03, 0.035, 1), roughness=0.95))

    # ── Front Fender (Refined) ──
    bpy.ops.mesh.primitive_torus_add(
        major_radius=WHEEL_RADIUS + 0.02,
        minor_radius=0.025,
        major_segments=64,
        minor_segments=16,
        location=(0, WHEELBASE, WHEEL_RADIUS),
        rotation=(math.pi / 2, 0, 0),
    )
    fender = bpy.context.active_object
    fender.name = "FrontFender"
    # Flatten sides
    fender.scale = (1.2, 1, 1)  


    # Edit mode: Cut bottom half + extrude back
    bpy.context.view_layer.objects.active = fender
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(fender.data)
    bm.verts.ensure_lookup_table()
    
    # Delete bottom half
    verts_to_delete = [v for v in bm.verts if v.co.y < -0.05] # Keep a bit more than half
    bmesh.ops.delete(bm, geom=verts_to_delete, context='VERTS')
    
    bmesh.update_edit_mesh(fender.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    set_mat(fender, m_body)
    set_smooth(fender)
    parts['fender'] = fender

    # ── Front fork tubes ──
    # Connect fender to stem
    for side_x in [-FORK_OFFSET, FORK_OFFSET]:
        # Upper tube
        fork_pts = [
            (side_x, WHEELBASE - 0.02, DECK_HEIGHT + 0.15), # Connect to frame
            (side_x, WHEELBASE, WHEEL_RADIUS + 0.12),
        ]
        upper = make_tube(f"ForkUpper_{'L' if side_x < 0 else 'R'}",
                          fork_pts, radius=0.016, material=m_body)
        parts[upper.name] = upper

        # Slider (Gold/Copper)
        lower_pts = [
            (side_x, WHEELBASE, WHEEL_RADIUS + 0.12),
            (side_x, WHEELBASE, WHEEL_RADIUS),
        ]
        lower = make_tube(f"ForkLower_{'L' if side_x < 0 else 'R'}",
                          lower_pts, radius=0.012,
                          material=mat("ForkSlider", (0.6, 0.4, 0.1, 1), metallic=0.9))
        parts[lower.name] = lower

    # ── Suspension Springs (Coil) ──
    for side_x in [-FORK_OFFSET, FORK_OFFSET]:
        spring = make_spring(
            f"Spring_{'L' if side_x < 0 else 'R'}",
            center=(side_x, WHEELBASE, WHEEL_RADIUS + 0.06),
            axis='Z',
            length=0.08,
            coils=SPRING_COILS,
            radius=SPRING_RADIUS,
            wire_r=SPRING_WIRE,
            material=m_copper,
        )
        parts[spring.name] = spring

    # ── Rear Swingarm ──
    for side_x in [-0.05, 0.05]:
        arm_pts = [
            (side_x, 0.15, DECK_HEIGHT + 0.06),
            (side_x, 0, WHEEL_RADIUS),
        ]
        arm = make_tube(f"Swingarm_{'L' if side_x < 0 else 'R'}",
                        arm_pts, radius=0.012, material=m_body)
        parts[arm.name] = arm

    # ── Handlebars (Curved) ──
    hbar_z = DECK_HEIGHT + STEM_HEIGHT
    hbar_y = WHEELBASE + math.sin(math.radians(STEM_TILT)) * 0.12

    # Continuous curved bar
    hbar_pts = [
        (-HBAR_WIDTH/2 - 0.05, hbar_y - 0.08, hbar_z), # Grip end
        (-HBAR_WIDTH*0.2, hbar_y, hbar_z + 0.03),      # Curve up
        (0, hbar_y + 0.02, hbar_z + 0.035),            # Center
        (HBAR_WIDTH*0.2, hbar_y, hbar_z + 0.03),
        (HBAR_WIDTH/2 + 0.05, hbar_y - 0.08, hbar_z),
    ]
    hbar = make_tube("Handlebar", hbar_pts, radius=0.014,
                     material=mat("Alloy", C_ALLOY, metallic=0.9))
    parts['handlebar'] = hbar

    # Grips
    for side in [-1, 1]:
        # Approximate location based on curve end
        gx = side * (HBAR_WIDTH/2 + 0.02)
        gy = hbar_y - 0.06
        gz = hbar_z
        bpy.ops.mesh.primitive_cylinder_add(
            radius=GRIP_RADIUS,
            depth=GRIP_LENGTH,
            location=(gx, gy, gz),
            rotation=(0, math.pi/2, math.radians(-15 * side)), # Angled grips
            vertices=24,
        )
        grip = bpy.context.active_object
        grip.name = f"Grip_{'L' if side < 0 else 'R'}"
        set_mat(grip, m_grip)
        parts[grip.name] = grip

    # ── Dashboard (Cowling style) ──
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, hbar_y + 0.04, hbar_z + 0.05))
    dash = bpy.context.active_object
    dash.scale = (0.08, 0.04, 0.01)
    dash.rotation_euler = (math.radians(-30), 0, 0)
    dash.name = "Dashboard"
    set_mat(dash, m_body)
    add_bevel(dash, 0.005, 3)
    parts['dash'] = dash

    # Screen
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, hbar_y + 0.038, hbar_z + 0.052))
    screen = bpy.context.active_object
    screen.scale = (0.07, 0.03, 0.001)
    screen.rotation_euler = (math.radians(-30), 0, 0)
    screen.name = "Screen"
    set_mat(screen, m_screen)
    parts['screen'] = screen

    # ── Headlight (Integrated Bar) ──
    # Mounted on stem
    hl_y = WHEELBASE - 0.02
    hl_z = DECK_HEIGHT + STEM_HEIGHT * 0.85
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, hl_y, hl_z))
    headlight = bpy.context.active_object
    headlight.scale = (0.04, 0.01, 0.005)
    headlight.name = "Headlight"
    set_mat(headlight, m_led_white)
    # Add a housing
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, hl_y + 0.005, hl_z))
    hl_house = bpy.context.active_object
    hl_house.scale = (0.045, 0.01, 0.01)
    hl_house.name = "HeadlightHousing"
    set_mat(hl_house, m_dark)

    # ── Battery LEDs (Stem Integration) ──
    for i in range(5):
        t = 0.4 + i * 0.06
        # Find position along stem line approximately
        ly = stem_base[1] + (stem_top[1] - stem_base[1]) * t - 0.035 # protrude slightly
        lz = stem_base[2] + (stem_top[2] - stem_base[2]) * t
        
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, ly, lz))
        led = bpy.context.active_object
        led.scale = (0.008, 0.004, 0.004)
        led.name = f"BatteryLED_{i}"
        set_mat(led, mat("BattGreen", C_BATT_GREEN, emission=2.0))
        parts[f'battery_led_{i}'] = led

    # ── Brake Light (Rear Fender Integration) ──
    # Create a small rear fender for the light
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.05, DECK_HEIGHT + 0.08))
    rfender = bpy.context.active_object
    rfender.scale = (0.04, 0.1, 0.01)
    rfender.rotation_euler = (math.radians(20), 0, 0)
    rfender.name = "RearFenderStub"
    set_mat(rfender, m_body)
    
    # The light itself
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.14, DECK_HEIGHT + 0.05))
    tail = bpy.context.active_object
    tail.scale = (0.03, 0.005, 0.01)
    tail.name = "BrakeLight"
    set_mat(tail, m_brake)
    parts['brake_light'] = tail

    return parts


# =============================================================================
# Scene Setup
# =============================================================================

def setup_scene():
    """Configure render, world, lights, camera."""
    scene = bpy.context.scene

    # Render engine
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.frame_end = 250000

    # World
    world = bpy.data.worlds.get("SDES_World") or bpy.data.worlds.new("SDES_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.008, 0.010, 0.018, 1)
        bg.inputs[1].default_value = 0.3

    # Key light (warm)
    bpy.ops.object.light_add(type='AREA', location=(2.5, -1.5, 3.5))
    key = bpy.context.active_object
    key.name = "KeyLight"
    key.data.energy = 350
    key.data.color = (1, 0.95, 0.88)
    key.data.size = 3
    key.rotation_euler = (math.radians(55), 0, math.radians(25))

    # Fill light (cool blue)
    bpy.ops.object.light_add(type='AREA', location=(-2, 2, 2.5))
    fill = bpy.context.active_object
    fill.name = "FillLight"
    fill.data.energy = 120
    fill.data.color = (0.8, 0.9, 1)
    fill.data.size = 2.5

    # Rim light (cyan accent)
    bpy.ops.object.light_add(type='AREA', location=(-1, 3, 1.5))
    rim = bpy.context.active_object
    rim.name = "RimLight"
    rim.data.energy = 200
    rim.data.color = (0.5, 0.85, 1)
    rim.data.size = 1.5

    # Ground reflection light
    bpy.ops.object.light_add(type='AREA', location=(0, 0.3, -0.2))
    gnd = bpy.context.active_object
    gnd.name = "GroundBounce"
    gnd.data.energy = 30
    gnd.data.color = (0.6, 0.8, 1)
    gnd.data.size = 4
    gnd.rotation_euler = (math.pi, 0, 0)

    # Camera
    bpy.ops.object.camera_add(
        location=(0.9, -0.6, 0.5),
        rotation=(math.radians(72), 0, math.radians(42)),
    )
    cam = bpy.context.active_object
    cam.name = "Camera"
    cam.data.lens = 55
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 1.0
    cam.data.dof.aperture_fstop = 2.4
    scene.camera = cam

    # Ground plane (reflective dark)
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0.3, 0))
    ground = bpy.context.active_object
    ground.name = "Ground"
    gnd_mat = mat("Ground", (0.015, 0.015, 0.02, 1), metallic=0.3,
                  roughness=0.85, specular=0.3)
    set_mat(ground, gnd_mat)


# =============================================================================
# Real-Time Telemetry Operator
# =============================================================================

class SDES_OT_connect(bpy.types.Operator):
    """Connect to SDES ZeroMQ and animate scooter."""
    bl_idname = "sdes.connect_telemetry"
    bl_label = "Connect SDES"
    bl_description = "Connect to SDES message bus for real-time 3D animation"

    _timer = None
    _sub = None
    _ctx = None
    _running = False
    _tick = 0

    # Telemetry
    speed = 0.0
    rpm = 0
    steer = 0.0
    soc = 85.0
    brake = "OFF"
    sus_f = 0.0
    sus_r = 0.0
    temp = 25.0

    def execute(self, context):
        if SDES_OT_connect._running:
            self.report({'WARNING'}, "Already connected!")
            return {'CANCELLED'}

        if HAS_ZMQ:
            try:
                self._ctx = zmq.Context()
                self._sub = self._ctx.socket(zmq.SUB)
                self._sub.connect(f"tcp://{ZMQ_HOST}:{ZMQ_PORT}")
                for topic in [b"ipc/display", b"motor/telemetry", b"steering/input",
                              b"brake/status", b"battery/status", b"suspension/status"]:
                    self._sub.setsockopt(zmq.SUBSCRIBE, topic)
                self._sub.setsockopt(zmq.RCVTIMEO, 0)
                self.report({'INFO'}, f"Connected to SDES @ {ZMQ_HOST}:{ZMQ_PORT}")
            except Exception as e:
                self.report({'ERROR'}, f"ZMQ error: {e}")
                return {'CANCELLED'}
        else:
            self.report({'INFO'}, "Demo mode (no pyzmq)")

        self._timer = context.window_manager.event_timer_add(0.05, window=context.window)
        context.window_manager.modal_handler_add(self)
        SDES_OT_connect._running = True
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'ESC':
            self.cancel(context)
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}

        self._tick += 1
        if HAS_ZMQ and self._sub:
            self._poll()
        else:
            self._demo()
        self._animate()

        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
        return {'PASS_THROUGH'}

    def cancel(self, context):
        if self._timer:
            context.window_manager.event_timer_remove(self._timer)
        if self._sub:
            self._sub.close()
        if self._ctx:
            self._ctx.term()
        SDES_OT_connect._running = False
        self.report({'INFO'}, "Disconnected")

    def _poll(self):
        try:
            while True:
                msg = self._sub.recv_multipart(zmq.NOBLOCK)
                topic = msg[0].decode()
                data = json.loads(msg[1])
                if topic == "motor/telemetry":
                    self.rpm = data.get("rpm", 0)
                    self.speed = data.get("speed_kmh", 0)
                    self.temp = data.get("motor_temp", 25)
                elif topic == "steering/input":
                    self.steer = data.get("steering_angle", 0)
                elif topic == "brake/status":
                    self.brake = data.get("brake_light", "OFF")
                elif topic == "battery/status":
                    self.soc = data.get("soc", 85)
                elif topic == "suspension/status":
                    self.sus_f = data.get("front_displacement_mm", 0)
                    self.sus_r = data.get("rear_displacement_mm", 0)
                elif topic == "ipc/display":
                    self.speed = data.get("speed_kmh", self.speed)
                    self.soc = data.get("battery_soc", self.soc)
        except zmq.Again:
            pass

    def _demo(self):
        t = self._tick * 0.05
        cycle = t % 25
        if cycle < 3:
            self.speed = (cycle / 3) * 22
        elif cycle < 8:
            self.speed = 20 + math.sin(t * 0.5) * 3
        elif cycle < 12:
            self.speed = max(0, 20 * (1 - (cycle - 8) / 4))
            self.brake = "ON"
        elif cycle < 15:
            self.speed = (cycle - 12) / 3 * 28
            self.brake = "OFF"
        elif cycle < 20:
            self.speed = 26 + math.sin(t * 0.3) * 3
            self.steer = 5 * math.sin(t * 1.2)
        elif cycle < 22:
            self.speed = max(0, 26 * (1 - (cycle - 20) / 2))
            self.brake = "FLASH"
        else:
            self.speed = 0
            self.brake = "OFF"
            self.steer = 0

        self.soc = max(0, 85 - t * 0.015)
        self.rpm = int(self.speed / 3.6 / (2 * math.pi * WHEEL_RADIUS) * 60)
        sf = max(0.1, self.speed / 25)
        self.sus_f = 3 + math.sin(t * 3) * 2 * sf
        self.sus_r = 4 + math.sin(t * 2.7) * 2.5 * sf

    def _animate(self):
        objs = {o.name: o for o in bpy.data.objects}

        # Wheels
        omega = 2 * math.pi * self.rpm / 60
        drot = omega * 0.05
        for prefix in ["Front", "Rear"]:
            tyre = objs.get(f"{prefix}_Tyre")
            if tyre:
                tyre.rotation_euler[1] += drot
            hub = objs.get(f"{prefix}_Hub")
            if hub:
                hub.rotation_euler[1] += drot
            disc = objs.get(f"{prefix}_Disc")
            if disc:
                disc.rotation_euler[1] += drot

        # Steering
        sr = math.radians(self.steer) * 0.3
        for name in ["FrontFender", "Front_Tyre", "Front_Hub", "Front_Disc",
                      "Front_Caliper"]:
            o = objs.get(name)
            if o:
                o.rotation_euler[2] = sr

        # Brake light
        bm = bpy.data.materials.get("BrakeLight")
        if bm:
            bsdf = bm.node_tree.nodes["Principled BSDF"]
            if self.brake == "ON":
                bsdf.inputs["Emission Strength"].default_value = 10.0
                bsdf.inputs["Emission Color"].default_value = C_BRAKE_ON
            elif self.brake == "FLASH":
                v = 15.0 if (self._tick % 6 < 3) else 0.0
                bsdf.inputs["Emission Strength"].default_value = v
                bsdf.inputs["Emission Color"].default_value = C_BRAKE_ON
            else:
                bsdf.inputs["Emission Strength"].default_value = 0.3
                bsdf.inputs["Emission Color"].default_value = C_BRAKE_OFF

        # Battery LEDs
        for i in range(5):
            led = objs.get(f"BatteryLED_{i}")
            if not led:
                continue
            threshold = (4 - i) * 20
            if self.soc > threshold:
                if self.soc > 50:
                    set_mat(led, mat("BattGreen", C_BATT_GREEN, emission=2.0))
                elif self.soc > 20:
                    set_mat(led, mat("BattYellow", C_BATT_YELLOW, emission=2.0))
                else:
                    set_mat(led, mat("BattRed", C_BATT_RED, emission=3.0))
            else:
                set_mat(led, mat("LEDOff", (0.015, 0.015, 0.015, 1), emission=0))

        # LED strip intensity (brighter at higher speed)
        led_mat = bpy.data.materials.get("LED_Cyan")
        if led_mat:
            bsdf = led_mat.node_tree.nodes["Principled BSDF"]
            intensity = 3.0 + (self.speed / 25) * 8.0
            bsdf.inputs["Emission Strength"].default_value = intensity

        # Suspension compression
        for side in ['L', 'R']:
            spring = objs.get(f"Spring_{side}")
            if spring:
                compression = self.sus_f * 0.001
                spring.scale[2] = max(0.5, 1.0 - compression * 2)

        rear_spr = objs.get("RearSpring")
        if rear_spr:
            compression = self.sus_r * 0.001
            rear_spr.scale[2] = max(0.5, 1.0 - compression * 2)


class SDES_OT_disconnect(bpy.types.Operator):
    bl_idname = "sdes.disconnect_telemetry"
    bl_label = "Disconnect SDES"

    def execute(self, context):
        SDES_OT_connect._running = False
        return {'FINISHED'}


# =============================================================================
# UI Panel
# =============================================================================

class SDES_PT_panel(bpy.types.Panel):
    bl_label = "SDES Digital Twin"
    bl_idname = "SDES_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "SDES"

    def draw(self, context):
        layout = self.layout
        running = SDES_OT_connect._running

        # Status
        box = layout.box()
        row = box.row()
        row.label(text="Status:", icon='LINKED' if running else 'UNLINKED')
        row.label(text="Connected" if running else "Disconnected")

        if not running:
            layout.operator("sdes.build_scene", icon='MESH_DATA')
            layout.operator("sdes.connect_telemetry", icon='PLAY')
        else:
            layout.operator("sdes.disconnect_telemetry", icon='PAUSE')

            box = layout.box()
            box.label(text="Telemetry", icon='AUTO')
            c = box.column(align=True)
            c.label(text=f"Speed: {SDES_OT_connect.speed:.1f} km/h")
            c.label(text=f"RPM: {SDES_OT_connect.rpm}")
            c.label(text=f"SOC: {SDES_OT_connect.soc:.1f}%")
            c.label(text=f"Motor: {SDES_OT_connect.temp:.1f}°C")
            c.label(text=f"Steering: {SDES_OT_connect.steer:.1f}°")
            c.label(text=f"Brake: {SDES_OT_connect.brake}")

        box = layout.box()
        box.label(text="Connection", icon='WORLD')
        c = box.column(align=True)
        c.label(text=f"ZMQ: {ZMQ_HOST}:{ZMQ_PORT}")
        c.label(text=f"pyzmq: {'found' if HAS_ZMQ else 'missing (demo)'}")


class SDES_OT_build(bpy.types.Operator):
    bl_idname = "sdes.build_scene"
    bl_label = "Build SDES Scooter"
    bl_description = "Generate the premium futuristic scooter model"

    def execute(self, context):
        build_full_scene()
        self.report({'INFO'}, "Premium SDES scooter built!")
        return {'FINISHED'}


# =============================================================================
# Registration & Auto-Build
# =============================================================================

classes = (SDES_OT_connect, SDES_OT_disconnect, SDES_OT_build, SDES_PT_panel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


def build_full_scene():
    """Build everything."""
    # Clean
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    _mat_cache.clear()

    # Materials we'll need
    m_tyre = mat("Tyre", C_TYRE, roughness=0.95)
    m_alloy = mat("Alloy", C_ALLOY, metallic=0.9, roughness=0.15)
    m_disc = mat("Disc", C_DISC, metallic=0.8, roughness=0.25)
    m_caliper = mat("Caliper", C_CALIPER, metallic=0.6, roughness=0.4)
    m_hub = mat("Hub", C_BODY, metallic=0.7, roughness=0.3)

    # Build wheels
    rear_parts = build_wheel("Rear", (0, 0, WHEEL_RADIUS),
                             m_tyre, m_alloy, m_disc, m_caliper, m_hub)
    front_parts = build_wheel("Front", (0, WHEELBASE, WHEEL_RADIUS),
                              m_tyre, m_alloy, m_disc, m_caliper, m_hub)

    # Build body
    body_parts = build_body_shell()

    # Setup scene
    setup_scene()

    total = len(bpy.data.objects)
    print(f"\n{'='*60}")
    print(f"  SDES Premium Scooter: {total} objects built")
    print(f"  pyzmq: {HAS_ZMQ}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    register()
    build_full_scene()
