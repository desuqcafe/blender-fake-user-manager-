# SPDX-License-Identifier: MIT
# Data Guardian - Blender Extension for protecting data from orphan purge
# Compatible with Blender 4.2+ / 5.0+

bl_info = {
    "name": "Data Guardian",
    "author": "desuqcafe",
    "version": (1, 1, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > Data Guardian",
    "description": "Automatically protect animations, materials, and other data from being purged",
    "warning": "",
    "doc_url": "",
    "category": "System",
}

import bpy
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup
from bpy.props import BoolProperty, IntProperty, StringProperty, EnumProperty
from bpy.app.handlers import persistent
import time

# =============================================================================
# Constants
# =============================================================================

# Data collections that support use_fake_user, organized by category
DATA_COLLECTIONS = {
    "Animation": [
        ("actions", "Actions", "Animation actions/clips"),
        ("movieclips", "Movie Clips", "Movie clip data-blocks"),
    ],
    "Materials & Shading": [
        ("materials", "Materials", "Material data-blocks"),
        ("node_groups", "Node Groups", "Shader and geometry node groups"),
        ("textures", "Textures", "Texture data-blocks"),
        ("images", "Images", "Image data-blocks"),
        ("worlds", "Worlds", "World/environment data-blocks"),
        ("lights", "Lights", "Light data-blocks"),
    ],
    "Geometry": [
        ("meshes", "Meshes", "Mesh data-blocks"),
        ("curves", "Curves", "Curve data-blocks"),
        ("armatures", "Armatures", "Armature data-blocks"),
        ("lattices", "Lattices", "Lattice data-blocks"),
        ("metaballs", "Metaballs", "Metaball data-blocks"),
        ("cameras", "Cameras", "Camera data-blocks"),
        ("objects", "Objects", "Object data-blocks"),
    ],
    "Other": [
        ("brushes", "Brushes", "Brush data-blocks"),
        ("palettes", "Palettes", "Color palette data-blocks"),
        ("texts", "Texts", "Text data-blocks"),
        ("particles", "Particle Systems", "Particle system settings"),
        ("fonts", "Fonts", "Font data-blocks"),
        ("masks", "Masks", "Mask data-blocks"),
    ],
}

# Flat list of all collection names
ALL_COLLECTIONS = [item[0] for category in DATA_COLLECTIONS.values() for item in category]

# Status levels for color coding
STATUS_SAFE = 'SAFE'
STATUS_WARNING = 'WARNING'
STATUS_DANGER = 'DANGER'

# Track collection counts for efficient auto-protect on create
_last_collection_counts = {}


# =============================================================================
# Utility Functions
# =============================================================================

def get_addon_preferences(context):
    """Get the add-on preferences."""
    addon = context.preferences.addons.get(__name__)
    if addon:
        return addon.preferences
    return None


def get_enabled_collections(context):
    """Get list of collection names that are enabled for protection."""
    prefs = get_addon_preferences(context)
    if not prefs:
        return []
    enabled = []
    for collection_name in ALL_COLLECTIONS:
        prop_name = f"protect_{collection_name}"
        if getattr(prefs, prop_name, False):
            enabled.append(collection_name)
    return enabled


def protect_collection(collection_name, dry_run=False):
    """
    Protect all items in a collection by setting use_fake_user.
    
    Args:
        collection_name: Name of the bpy.data collection
        dry_run: If True, only count items without modifying
        
    Returns:
        Tuple of (protected_count, item_names)
    """
    collection = getattr(bpy.data, collection_name, None)
    if collection is None:
        return 0, []
    
    protected = []
    for item in collection:
        # Protect any item that doesn't already have fake user
        if not item.use_fake_user:
            if not dry_run:
                item.use_fake_user = True
            protected.append(item.name)
    
    return len(protected), protected


def get_orphan_report():
    """
    Generate a report of all orphan data at risk.
    
    Returns:
        Dict mapping collection names to lists of orphan item names
    """
    report = {}
    for collection_name in ALL_COLLECTIONS:
        collection = getattr(bpy.data, collection_name, None)
        if collection is None:
            continue
        
        orphans = [
            item.name for item in collection
            if item.users == 0 and not item.use_fake_user
        ]
        
        if orphans:
            report[collection_name] = orphans
    
    return report


def get_protected_count():
    """Get count of items protected by fake user per collection."""
    counts = {}
    for collection_name in ALL_COLLECTIONS:
        collection = getattr(bpy.data, collection_name, None)
        if collection is None:
            continue
        
        count = sum(1 for item in collection if item.use_fake_user)
        if count > 0:
            counts[collection_name] = count
    
    return counts


def get_total_protected():
    """Get total number of protected items."""
    return sum(get_protected_count().values())


def get_total_orphans():
    """Get total number of orphan items at risk."""
    report = get_orphan_report()
    return sum(len(items) for items in report.values())


def get_status_level(context):
    """
    Determine the current protection status level.
    
    Returns:
        Tuple of (status_level, status_message)
    """
    enabled = get_enabled_collections(context)
    
    if not enabled:
        return STATUS_DANGER, "No protection enabled"
    
    orphan_report = get_orphan_report()
    
    # Check if there are orphans in enabled categories
    orphans_in_enabled = sum(
        len(items) for name, items in orphan_report.items() 
        if name in enabled
    )
    
    if orphans_in_enabled > 0:
        return STATUS_WARNING, f"{orphans_in_enabled} unprotected item(s)"
    
    protected = get_total_protected()
    if protected > 0:
        return STATUS_SAFE, f"{protected} item(s) protected"
    
    return STATUS_SAFE, "All clear"


def get_status_icon(status):
    """Get the appropriate icon for a status level."""
    icons = {
        STATUS_SAFE: 'CHECKMARK',
        STATUS_WARNING: 'ERROR',
        STATUS_DANGER: 'CANCEL',
    }
    return icons.get(status, 'QUESTION')


# =============================================================================
# Session History Tracking
# =============================================================================

class ProtectionHistory:
    """Track protection actions during the session."""
    _history = []
    _max_entries = 50
    
    @classmethod
    def add_entry(cls, action, details):
        """Add an entry to the history."""
        entry = {
            'time': time.strftime("%H:%M:%S"),
            'action': action,
            'details': details,
        }
        cls._history.insert(0, entry)
        if len(cls._history) > cls._max_entries:
            cls._history.pop()
    
    @classmethod
    def get_history(cls):
        """Get the history list."""
        return cls._history
    
    @classmethod
    def clear(cls):
        """Clear the history."""
        cls._history = []


# =============================================================================
# Handlers & Timers
# =============================================================================

@persistent
def auto_protect_on_save(dummy):
    """Handler that runs before save to auto-protect enabled data types."""
    prefs = bpy.context.preferences.addons.get(__name__)
    if prefs is None:
        return
    
    prefs = prefs.preferences
    if not prefs.auto_protect_on_save:
        return
    
    total_protected = 0
    details = []
    
    for collection_name in ALL_COLLECTIONS:
        prop_name = f"protect_{collection_name}"
        if getattr(prefs, prop_name, False):
            count, names = protect_collection(collection_name)
            if count > 0:
                total_protected += count
                details.append(f"{collection_name}: {count}")
    
    if total_protected > 0:
        msg = f"Auto-protected {total_protected} item(s)"
        print(f"[Data Guardian] {msg}: {', '.join(details)}")
        ProtectionHistory.add_entry("Auto-Save", f"{total_protected} items")
        
        # Show popup if enabled
        if prefs.show_popup_notification:
            def draw_popup(self, context):
                self.layout.label(text=f"Protected {total_protected} item(s)", icon='FAKE_USER_ON')
                for detail in details[:5]:
                    self.layout.label(text=f"  • {detail}")
            
            bpy.context.window_manager.popup_menu(draw_popup, title="Data Guardian", icon='INFO')


def auto_protect_timer():
    """Periodically check for new unprotected data - only acts when items are added."""
    global _last_collection_counts
    
    # Check if context is valid (not during render, etc.)
    try:
        if not bpy.context or not bpy.context.preferences:
            return 10.0
    except RuntimeError:
        return 10.0
    
    prefs = bpy.context.preferences.addons.get(__name__)
    if not prefs or not prefs.preferences.auto_protect_on_create:
        return 10.0
    
    prefs = prefs.preferences
    total_protected = 0
    
    for collection_name in ALL_COLLECTIONS:
        prop_name = f"protect_{collection_name}"
        if not getattr(prefs, prop_name, False):
            continue
        
        collection = getattr(bpy.data, collection_name, None)
        if collection is None:
            continue
        
        current_count = len(collection)
        last_count = _last_collection_counts.get(collection_name, 0)
        
        # Only protect if new items were added
        if current_count > last_count:
            for item in collection:
                if not item.use_fake_user:
                    item.use_fake_user = True
                    total_protected += 1
        
        _last_collection_counts[collection_name] = current_count
    
    if total_protected > 0:
        print(f"[Data Guardian] Auto-protected {total_protected} new item(s)")
        ProtectionHistory.add_entry("Auto-Create", f"{total_protected} items")
    
    return 10.0  # Check every 10 seconds


# =============================================================================
# Operators
# =============================================================================

class DATAGUARDIAN_OT_protect_all(Operator):
    """Protect all enabled data types with fake user"""
    bl_idname = "data_guardian.protect_all"
    bl_label = "Protect All Now"
    bl_description = "Apply fake user to all orphan data in enabled categories"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        enabled = get_enabled_collections(context)
        
        if not enabled:
            self.report({'WARNING'}, "No data types enabled for protection")
            return {'CANCELLED'}
        
        total_protected = 0
        details = []
        
        for collection_name in enabled:
            count, names = protect_collection(collection_name)
            if count > 0:
                total_protected += count
                details.append(f"{collection_name}: {count}")
        
        if total_protected > 0:
            ProtectionHistory.add_entry("Manual Protect", f"{total_protected} items")
            self.report({'INFO'}, f"Protected {total_protected} item(s): {', '.join(details)}")
        else:
            self.report({'INFO'}, "No orphan data found - everything is already safe!")
        
        return {'FINISHED'}


class DATAGUARDIAN_OT_check_orphans(Operator):
    """Check for orphan data at risk of being purged"""
    bl_idname = "data_guardian.check_orphans"
    bl_label = "Check Orphan Data"
    bl_description = "Scan for data that will be deleted on save"
    bl_options = {'REGISTER'}
    
    def execute(self, context):
        report = get_orphan_report()
        
        if not report:
            self.report({'INFO'}, "No orphan data found - you're safe!")
            return {'FINISHED'}
        
        total = sum(len(items) for items in report.values())
        
        def draw_popup(self, context):
            layout = self.layout
            layout.label(text=f"Found {total} item(s) at risk!", icon='ERROR')
            layout.separator()
            
            # Limit display for large reports
            max_categories = 5
            max_items_per_category = 3
            categories_shown = 0
            
            for collection_name, items in report.items():
                if categories_shown >= max_categories:
                    remaining_categories = len(report) - max_categories
                    layout.label(text=f"... and {remaining_categories} more categories", icon='INFO')
                    break
                
                box = layout.box()
                row = box.row()
                row.label(text=f"{collection_name}", icon='DOT')
                row.label(text=f"({len(items)})")
                
                col = box.column(align=True)
                for name in items[:max_items_per_category]:
                    col.label(text=f"  • {name}")
                if len(items) > max_items_per_category:
                    col.label(text=f"  ... and {len(items) - max_items_per_category} more")
                
                categories_shown += 1
            
            layout.separator()
            
            # Protect button right in the popup
            row = layout.row()
            row.scale_y = 1.5
            row.operator("data_guardian.protect_all", text="Protect All Now", icon='FAKE_USER_ON')
        
        context.window_manager.popup_menu(draw_popup, title="Orphan Data Report", icon='ERROR')
        
        self.report({'WARNING'}, f"Found {total} orphan item(s) at risk!")
        return {'FINISHED'}


class DATAGUARDIAN_OT_clear_fake_users(Operator):
    """Remove fake user from all items in enabled categories"""
    bl_idname = "data_guardian.clear_fake_users"
    bl_label = "Clear Fake Users"
    bl_description = "Remove fake user protection from enabled categories. Use with caution!"
    bl_options = {'REGISTER', 'UNDO'}
    
    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)
    
    def execute(self, context):
        enabled = get_enabled_collections(context)
        total_cleared = 0
        
        for collection_name in enabled:
            collection = getattr(bpy.data, collection_name, None)
            if collection is None:
                continue
            
            for item in collection:
                if item.use_fake_user:
                    item.use_fake_user = False
                    total_cleared += 1
        
        ProtectionHistory.add_entry("Clear Protection", f"{total_cleared} items")
        self.report({'INFO'}, f"Cleared fake user from {total_cleared} item(s)")
        return {'FINISHED'}


class DATAGUARDIAN_OT_select_preset(Operator):
    """Apply a preset selection of data types"""
    bl_idname = "data_guardian.select_preset"
    bl_label = "Select Preset"
    bl_description = "Apply a preset selection of data types to protect"
    bl_options = {'REGISTER'}
    
    preset: EnumProperty(
        name="Preset",
        items=[
            ('ANIMATOR', "Animator", "Actions only - for animators"),
            ('ARTIST', "3D Artist", "Materials, textures, images, node groups"),
            ('ALL', "Everything", "Protect all data types"),
            ('NONE', "None", "Disable all protection"),
        ]
    )
    
    def execute(self, context):
        prefs = get_addon_preferences(context)
        if not prefs:
            return {'CANCELLED'}
        
        # Reset all to False first
        for collection_name in ALL_COLLECTIONS:
            prop_name = f"protect_{collection_name}"
            setattr(prefs, prop_name, False)
        
        # Apply preset
        if self.preset == 'ANIMATOR':
            prefs.protect_actions = True
            
        elif self.preset == 'ARTIST':
            prefs.protect_materials = True
            prefs.protect_node_groups = True
            prefs.protect_textures = True
            prefs.protect_images = True
            prefs.protect_worlds = True
            
        elif self.preset == 'ALL':
            for collection_name in ALL_COLLECTIONS:
                prop_name = f"protect_{collection_name}"
                setattr(prefs, prop_name, True)
        
        ProtectionHistory.add_entry("Preset Applied", self.preset)
        self.report({'INFO'}, f"Applied '{self.preset}' preset")
        return {'FINISHED'}


class DATAGUARDIAN_OT_show_history(Operator):
    """Show protection history for this session"""
    bl_idname = "data_guardian.show_history"
    bl_label = "Show History"
    bl_description = "View protection actions from this session"
    bl_options = {'REGISTER'}
    
    def execute(self, context):
        history = ProtectionHistory.get_history()
        
        if not history:
            self.report({'INFO'}, "No protection actions this session")
            return {'FINISHED'}
        
        def draw_popup(self, context):
            layout = self.layout
            layout.label(text="Session History", icon='TIME')
            layout.separator()
            
            for entry in history[:10]:
                row = layout.row()
                row.label(text=f"[{entry['time']}]")
                row.label(text=entry['action'])
                row.label(text=entry['details'])
        
        context.window_manager.popup_menu(draw_popup, title="Protection History", icon='TIME')
        return {'FINISHED'}


# =============================================================================
# UI Panels
# =============================================================================

class DATAGUARDIAN_PT_main_panel(Panel):
    """Main panel in the 3D View sidebar"""
    bl_label = "Data Guardian"
    bl_idname = "DATAGUARDIAN_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Data Guardian"
    
    def draw_header(self, context):
        status, _ = get_status_level(context)
        self.layout.label(text="", icon=get_status_icon(status))
    
    def draw(self, context):
        layout = self.layout
        prefs = get_addon_preferences(context)
        
        if not prefs:
            layout.label(text="Preferences not available", icon='ERROR')
            return
        
        # Status box with color coding
        status, status_msg = get_status_level(context)
        
        box = layout.box()
        row = box.row()
        row.label(text="Status:", icon=get_status_icon(status))
        
        # Color the status text
        if status == STATUS_SAFE:
            row.label(text=status_msg)
        elif status == STATUS_WARNING:
            row.alert = True
            row.label(text=status_msg)
        else:
            row.alert = True
            row.label(text=status_msg)
        
        # Show protected counts
        counts = get_protected_count()
        if counts:
            col = box.column(align=True)
            for name, count in list(counts.items())[:5]:
                col.label(text=f"  {name}: {count}", icon='CHECKMARK')
            if len(counts) > 5:
                col.label(text=f"  ... and {len(counts) - 5} more categories")
        
        # Auto-protect toggles
        layout.separator()
        col = layout.column(align=True)
        col.prop(prefs, "auto_protect_on_save", text="Auto-Protect on Save", icon='FILE_TICK')
        col.prop(prefs, "auto_protect_on_create", text="Auto-Protect on Create", icon='ADD')
        
        # Action buttons
        layout.separator()
        col = layout.column(align=True)
        col.scale_y = 1.3
        col.operator("data_guardian.protect_all", icon='FAKE_USER_ON')
        col.operator("data_guardian.check_orphans", icon='VIEWZOOM')
        
        # Presets
        layout.separator()
        layout.label(text="Quick Presets:", icon='PRESET')
        row = layout.row(align=True)
        op = row.operator("data_guardian.select_preset", text="Animator")
        op.preset = 'ANIMATOR'
        op = row.operator("data_guardian.select_preset", text="Artist")
        op.preset = 'ARTIST'
        op = row.operator("data_guardian.select_preset", text="All")
        op.preset = 'ALL'


class DATAGUARDIAN_PT_settings_panel(Panel):
    """Settings sub-panel"""
    bl_label = "Protected Data Types"
    bl_idname = "DATAGUARDIAN_PT_settings_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Data Guardian"
    bl_parent_id = "DATAGUARDIAN_PT_main_panel"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        prefs = get_addon_preferences(context)
        
        if not prefs:
            return
        
        for category_name, items in DATA_COLLECTIONS.items():
            box = layout.box()
            box.label(text=category_name, icon='DOT')
            col = box.column(align=True)
            
            for collection_name, label, description in items:
                prop_name = f"protect_{collection_name}"
                col.prop(prefs, prop_name, text=label)


class DATAGUARDIAN_PT_advanced_panel(Panel):
    """Advanced options sub-panel"""
    bl_label = "Advanced"
    bl_idname = "DATAGUARDIAN_PT_advanced_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Data Guardian"
    bl_parent_id = "DATAGUARDIAN_PT_main_panel"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        prefs = get_addon_preferences(context)
        
        if not prefs:
            return
        
        col = layout.column(align=True)
        col.prop(prefs, "auto_protect_on_save")
        col.prop(prefs, "auto_protect_on_create")
        col.prop(prefs, "show_popup_notification")
        
        layout.separator()
        layout.operator("data_guardian.show_history", icon='TIME')
        
        layout.separator()
        layout.label(text="Danger Zone:", icon='ERROR')
        row = layout.row()
        row.alert = True
        row.operator("data_guardian.clear_fake_users", icon='FAKE_USER_OFF')


# =============================================================================
# Add-on Preferences
# =============================================================================

class DATAGUARDIAN_Preferences(AddonPreferences):
    bl_idname = __name__
    
    # Auto-protect settings
    auto_protect_on_save: BoolProperty(
        name="Auto-Protect on Save",
        description="Automatically protect orphan data when saving the file",
        default=True
    )
    
    auto_protect_on_create: BoolProperty(
        name="Auto-Protect on Create",
        description="Automatically protect new data as it's created (checks every 10 seconds)",
        default=False
    )
    
    show_popup_notification: BoolProperty(
        name="Show Popup Notifications",
        description="Show popup when data is auto-protected on save",
        default=True
    )
    
    # ===================
    # Animation
    # ===================
    protect_actions: BoolProperty(name="Actions", default=True,
        description="Protect animation actions")
    protect_movieclips: BoolProperty(name="Movie Clips", default=False,
        description="Protect movie clip data")
    
    # ===================
    # Materials & Shading
    # ===================
    protect_materials: BoolProperty(name="Materials", default=False,
        description="Protect materials")
    protect_node_groups: BoolProperty(name="Node Groups", default=False,
        description="Protect shader and geometry node groups")
    protect_textures: BoolProperty(name="Textures", default=False,
        description="Protect textures")
    protect_images: BoolProperty(name="Images", default=False,
        description="Protect images")
    protect_worlds: BoolProperty(name="Worlds", default=False,
        description="Protect world/environment settings")
    protect_lights: BoolProperty(name="Lights", default=False,
        description="Protect light data")
    
    # ===================
    # Geometry
    # ===================
    protect_meshes: BoolProperty(name="Meshes", default=False,
        description="Protect mesh data")
    protect_curves: BoolProperty(name="Curves", default=False,
        description="Protect curve data")
    protect_armatures: BoolProperty(name="Armatures", default=False,
        description="Protect armature data")
    protect_lattices: BoolProperty(name="Lattices", default=False,
        description="Protect lattice data")
    protect_metaballs: BoolProperty(name="Metaballs", default=False,
        description="Protect metaball data")
    protect_cameras: BoolProperty(name="Cameras", default=False,
        description="Protect camera data")
    protect_objects: BoolProperty(name="Objects", default=False,
        description="Protect object data")
    
    # ===================
    # Other
    # ===================
    protect_brushes: BoolProperty(name="Brushes", default=False,
        description="Protect brushes")
    protect_palettes: BoolProperty(name="Palettes", default=False,
        description="Protect color palettes")
    protect_texts: BoolProperty(name="Texts", default=False,
        description="Protect text data-blocks")
    protect_particles: BoolProperty(name="Particle Systems", default=False,
        description="Protect particle system settings")
    protect_fonts: BoolProperty(name="Fonts", default=False,
        description="Protect font data")
    protect_masks: BoolProperty(name="Masks", default=False,
        description="Protect mask data")
    
    def draw(self, context):
        layout = self.layout
        
        # Main settings
        box = layout.box()
        box.label(text="General Settings", icon='PREFERENCES')
        box.prop(self, "auto_protect_on_save")
        box.prop(self, "auto_protect_on_create")
        box.prop(self, "show_popup_notification")
        
        # Data type toggles
        layout.separator()
        layout.label(text="Data Types to Protect:", icon='FAKE_USER_ON')
        
        for category_name, items in DATA_COLLECTIONS.items():
            box = layout.box()
            box.label(text=category_name)
            row = box.row(align=True)
            for collection_name, label, description in items:
                prop_name = f"protect_{collection_name}"
                row.prop(self, prop_name, text=label, toggle=True)


# =============================================================================
# Registration
# =============================================================================

classes = (
    DATAGUARDIAN_Preferences,
    DATAGUARDIAN_OT_protect_all,
    DATAGUARDIAN_OT_check_orphans,
    DATAGUARDIAN_OT_clear_fake_users,
    DATAGUARDIAN_OT_select_preset,
    DATAGUARDIAN_OT_show_history,
    DATAGUARDIAN_PT_main_panel,
    DATAGUARDIAN_PT_settings_panel,
    DATAGUARDIAN_PT_advanced_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    # Add save handler
    if auto_protect_on_save not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(auto_protect_on_save)
    
    # Add timer for auto-protect on create
    if not bpy.app.timers.is_registered(auto_protect_timer):
        bpy.app.timers.register(auto_protect_timer, first_interval=10.0)
    
    print("[Data Guardian] Add-on registered successfully!")


def unregister():
    # Remove timer
    if bpy.app.timers.is_registered(auto_protect_timer):
        bpy.app.timers.unregister(auto_protect_timer)
    
    # Remove save handler
    if auto_protect_on_save in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.remove(auto_protect_on_save)
    
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    
    print("[Data Guardian] Add-on unregistered")


if __name__ == "__main__":
    register()