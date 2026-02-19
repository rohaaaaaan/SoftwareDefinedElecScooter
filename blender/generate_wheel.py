import bpy
import bmesh
import math

def create_material(name, color, metallic=0.0, roughness=0.5):
    """Creates a simple principled BSDF material."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    
    # Adapt for Blender 4.0+ where inputs might be different or for 3.x
    if bsdf:
        bsdf.inputs['Base Color'].default_value = color
        bsdf.inputs['Metallic'].default_value = metallic
        bsdf.inputs['Roughness'].default_value = roughness
        
    return mat

def create_tyre(radius=0.3, width=0.15, tube_radius=0.08):
    """Creates the rubber tyre using a torus."""
    bpy.ops.mesh.primitive_torus_add(
        align='WORLD', 
        location=(0, 0, 0), 
        rotation=(math.radians(90), 0, 0),
        major_radius=radius - tube_radius, 
        minor_radius=tube_radius,
        major_segments=64,
        minor_segments=32
    )
    tyre = bpy.context.active_object
    tyre.name = "Tyre"
    
    # Smooth shading
    bpy.ops.object.shade_smooth()
    
    # Assign material
    mat = create_material("Rubber_Black", (0.05, 0.05, 0.05, 1.0), metallic=0.1, roughness=0.8)
    tyre.data.materials.append(mat)
    
    return tyre

def create_rim(radius=0.22, width=0.12):
    """Creates the metal rim using a cylinder."""
    bpy.ops.mesh.primitive_cylinder_add(
        radius=radius, 
        depth=width, 
        align='WORLD', 
        location=(0, 0, 0), 
        rotation=(math.radians(90), 0, 0),
        vertices=32
    )
    rim = bpy.context.active_object
    rim.name = "Rim"
    
    # Inset faces to make it look like a rim
    # This is a simple representation
    
    bpy.ops.object.shade_smooth()
    
    # Assign material
    mat = create_material("Metal_Silver", (0.8, 0.8, 0.8, 1.0), metallic=0.9, roughness=0.2)
    rim.data.materials.append(mat)
    
    return rim

def create_spokes(rim_radius=0.22, hub_radius=0.05, width=0.02, count=5):
    """Creates spokes connecting hub and rim."""
    spokes_collection = []
    
    for i in range(count):
        angle = (2 * math.pi / count) * i
        
        # Calculate position (midpoint between hub and rim)
        mid_radius = (rim_radius + hub_radius) / 2
        y = mid_radius * math.cos(angle)
        z = mid_radius * math.sin(angle)
        
        # Length of spoke
        length = rim_radius - hub_radius
        
        bpy.ops.mesh.primitive_cube_add(
            size=1,
            align='WORLD',
            location=(0, y, z),
            scale=(width, length, width/2) # Flat spokes
        )
        spoke = bpy.context.active_object
        spoke.name = f"Spoke_{i}"
        
        # Rotate to align with radius
        # The cube is created axis-aligned. We need to rotate it around X-axis (since wheel is facing X)
        # Actually wheel is rotated 90deg on X, so it faces Y axis?
        # Let's adjust rotation logic.
        # Cylinder was rotated (90, 0, 0). So it lays on Y axis.
        # Let's simple rotate the spoke around X axis to match the angle
        spoke.rotation_euler = (math.radians(90) - angle, 0, 0) # Adjust as needed based on orientation
        # Wait, if wheel is rotated 90 on X, the 'face' is creating a circle in X-Z plane? No.
        # Cylinder default: Z is up. Rot 90 X -> Z points to -Y. Top circle is now on X-Z plane? No.
        # Let's stick to world coordinates.
        # Wheel axis is Y axis (if we rotate cylinder 90 on X, it aligns with Y? Default cylinder aligns with Z).
        # Cylinder (radius r, depth d) along Z.
        # Rot(90, 0, 0) -> Z becomes -Y (or +Y depending on handness).
        # So wheel axle is Y axis.
        # Spokes should radiate in X-Z plane.
        
        # Re-calc position for X-Z plane radiation
        x = mid_radius * math.cos(angle)
        z = mid_radius * math.sin(angle)
        spoke.location = (x, 0, z)
        
        # Rotate around Y axis (axle) to point outward
        spoke.rotation_euler = (0, -angle, 0)
        
        # Scale: x=length, y=thickness, z=width
        spoke.scale = (length, width, width)
        
        mat = create_material("Metal_Silver", (0.8, 0.8, 0.8, 1.0), metallic=0.9, roughness=0.2)
        spoke.data.materials.append(mat)
        spokes_collection.append(spoke)
        
    return spokes_collection

def create_wheel_assembly():
    """Main function to assemble the wheel."""
    
    # cleanup existing
    for obj in bpy.data.objects:
        if obj.name in ["Tyre", "Rim", "Hub"] or obj.name.startswith("Spoke"):
            bpy.data.objects.remove(obj, do_unlink=True)
            
    tyre = create_tyre()
    rim = create_rim()
    
    # Hub
    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.05, 
        depth=0.20, 
        align='WORLD', 
        location=(0, 0, 0), 
        rotation=(math.radians(90), 0, 0)
    )
    hub = bpy.context.active_object
    hub.name = "Hub"
    mat = create_material("Metal_Dark", (0.2, 0.2, 0.2, 1.0), metallic=0.8, roughness=0.4)
    hub.data.materials.append(mat)
    
    spokes = create_spokes()
    
    # Parent everything to Hub for easy movement
    for obj in [tyre, rim] + spokes:
        obj.parent = hub
        
    print("Wheel created successfully!")

# Run it
create_wheel_assembly()
