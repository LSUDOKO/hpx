//  Copyright (c) 2026 Arpit Singh
//
//  SPDX-License-Identifier: BSL-1.0
//  Distributed under the Boost Software License, Version 1.0. (See accompanying
//  file LICENSE_1_0.txt or copy at http://www.boost.org/LICENSE_1_0.txt)

#include <hpx/hpx_main.hpp>
#include <hpx/include/actions.hpp>
#include <hpx/include/components.hpp>
#include <hpx/include/naming.hpp>
#include <hpx/include/runtime.hpp>
#include <hpx/modules/async_colocated.hpp>
#include <hpx/modules/parcelset_base.hpp>
#include <hpx/modules/runtime_distributed.hpp>
#include <hpx/modules/testing.hpp>

#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <utility>

std::atomic<int> instances{0};
hpx::promise<void> constructor_release;
hpx::naming::address created_address;
hpx::naming::gid_type created_id;

struct test_server
  : hpx::components::migration_support<
        hpx::components::component_base<test_server>>
{
    using base_type = hpx::components::migration_support<
        hpx::components::component_base<test_server>>;

    explicit test_server(hpx::id_type const& started)
    {
        ++instances;
        hpx::set_lco_value(started, true);
        constructor_release.get_future().get();
    }

    test_server(test_server const& other)
      : base_type(other)
    {
        ++instances;
    }

    test_server(test_server&&) noexcept
    {
        ++instances;
    }

    ~test_server()
    {
        --instances;
    }

    hpx::naming::address get_current_address() const
    {
        auto const addr = base_type::get_current_address();
        created_address = addr;
        return addr;
    }

    hpx::naming::gid_type get_base_gid(hpx::naming::gid_type const& assign =
            hpx::naming::invalid_gid) const
    {
        auto const id = base_type::get_base_gid(assign);
        if (assign)
            created_id = id;
        return id;
    }

    template <typename Archive>
    void serialize(Archive&, unsigned)
    {
    }
};

using server_type = hpx::components::component<test_server>;
HPX_REGISTER_COMPONENT(server_type, test_server)

void lose_locality(std::uint32_t locality)
{
    hpx::parcelset::detail::locality_lost(locality);
}
HPX_PLAIN_ACTION(lose_locality, lose_locality_action)

void rejoin_locality(std::uint32_t locality)
{
    hpx::parcelset::detail::locality_rejoined(locality, 2);
}
HPX_PLAIN_ACTION(rejoin_locality, rejoin_locality_action)

void release_constructor()
{
    constructor_release.set_value();
}
HPX_PLAIN_ACTION(release_constructor, release_constructor_action)

int get_instances()
{
    return instances.load();
}
HPX_PLAIN_ACTION(get_instances, get_instances_action)

void clean_up()
{
    if (instances.load() != 0 && created_address)
    {
        hpx::components::server::destroy_component(
            created_id, created_address);
    }
}
HPX_PLAIN_ACTION(clean_up, clean_up_action)

int main()
{
    auto const localities = hpx::find_all_localities();
    HPX_TEST_EQ(localities.size(), std::size_t(3));
    if (localities.size() != 3)
        return hpx::util::report_errors();

    auto const& home = localities[1];
    auto const& target = localities[2];
    auto const home_id = hpx::naming::get_locality_id_from_id(home);
    auto const target_id = hpx::naming::get_locality_id_from_id(target);

    hpx::distributed::promise<bool> started;
    auto started_future = started.get_future();
    auto creation = hpx::new_<test_server>(
        hpx::named_target(target, home), started.get_id());

    bool const entered = started_future.wait_for(std::chrono::seconds(10)) ==
        hpx::future_status::ready;
    HPX_TEST(entered);
    if (entered)
    {
        started_future.get();
        std::cout << "Constructor is suspended on target " << target_id
                  << "; no object id has been bound.\n";

        lose_locality_action()(target, home_id);
        lose_locality_action()(home, target_id);

        bool const ready = creation.wait_for(std::chrono::seconds(10)) ==
            hpx::future_status::ready;
        HPX_TEST(ready);
        if (ready)
        {
            bool failed = false;
            try
            {
                creation.get();
            }
            catch (hpx::exception const& e)
            {
                failed = true;
                std::cout << "Creation failed as expected: " << e.what()
                          << '\n';
            }
            HPX_TEST(failed);
        }
    }

    release_constructor_action()(target);
    auto const deadline = std::chrono::steady_clock::now() +
        std::chrono::seconds(5);
    int live = get_instances_action()(target);
    while (live != 0 && std::chrono::steady_clock::now() < deadline)
    {
        hpx::this_thread::sleep_for(std::chrono::milliseconds(10));
        live = get_instances_action()(target);
    }
    std::cout << "Live target instances after failed creation: " << live
              << " (expected 0).\n";
    HPX_TEST_EQ(live, 0);

    rejoin_locality_action()(target, home_id);
    rejoin_locality_action()(home, target_id);
    clean_up_action()(target);
    std::cout << "Live target instances after explicit probe cleanup: "
              << get_instances_action()(target) << '\n';
    return hpx::util::report_errors();
}
