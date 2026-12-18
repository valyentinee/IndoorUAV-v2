#include "IndoorGameInstance.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, Indoor, "Indoor");

// Bypass editor selection and actor factories in NullRHI map commandlets.
AActor* UIndoorMapLibrary::SpawnDirect(UWorld* World, TSubclassOf<AActor> ActorClass, FRotator Rotation)
{
    if (!World || !ActorClass) return nullptr;
    FActorSpawnParameters Params;
    Params.ObjectFlags |= RF_Transactional;
    Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
    AActor* Actor = World->SpawnActor<AActor>(ActorClass, FVector::ZeroVector, Rotation, Params);
    if (Actor) Actor->MarkPackageDirty();
    return Actor;
}

void UIndoorGameInstance::Init()
{
    Super::Init();
    if (FParse::Param(FCommandLine::Get(), TEXT("IndoorPose")))
    {
        Ticker = FTSTicker::GetCoreTicker().AddTicker(
            FTickerDelegate::CreateUObject(this, &UIndoorGameInstance::TickObserver), 0.01f);
    }
}

bool UIndoorGameInstance::TickObserver(float)
{
    if (!GetWorld()) return true;
    if (Proxy.IsValid())
    {
        PollCollision(Proxy.Get());
        return true;
    }
    for (TActorIterator<AActor> It(GetWorld()); It; ++It)
    {
        if (It->GetFName() != FName(TEXT("Drone1"))) continue;
        if (auto* Body = Cast<UStaticMeshComponent>(It->GetRootComponent()))
        {
            Body->SetSimulatePhysics(false);
            Body->SetVisibility(false, false);
            Body->SetHiddenInGame(true, false);
            Body->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
            Body->SetCollisionResponseToAllChannels(ECR_Block);
            Proxy = Body;
            break;
        }
    }
    return true;
}

void UIndoorGameInstance::Shutdown()
{
    if (Ticker.IsValid()) FTSTicker::GetCoreTicker().RemoveTicker(Ticker);
    Super::Shutdown();
}
