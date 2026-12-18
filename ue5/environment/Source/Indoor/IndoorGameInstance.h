#pragma once

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Engine/GameInstance.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "IndoorGameInstance.generated.h"

class UStaticMeshComponent;

UCLASS()
class INDOOR_API UIndoorMapLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()

public:
    UFUNCTION(BlueprintCallable, Category="Indoor")
    static AActor* SpawnDirect(UWorld* World, TSubclassOf<AActor> ActorClass, FRotator Rotation);
};

UCLASS()
class INDOOR_API UIndoorGameInstance : public UGameInstance
{
    GENERATED_BODY()

public:
    virtual void Init() override;
    virtual void Shutdown() override;

private:
    bool TickObserver(float Delta);
    void PollCollision(UStaticMeshComponent* Body);
    FString LastQuery;
    FTSTicker::FDelegateHandle Ticker;
    TWeakObjectPtr<UStaticMeshComponent> Proxy;
};
