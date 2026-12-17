using UnrealBuildTool;

public class IndoorEditorTarget : TargetRules
{
    public IndoorEditorTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.V6;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
        ExtraModuleNames.Add("Indoor");
    }
}
